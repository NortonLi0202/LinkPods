package local.airpods.handoffprobe;

import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import android.os.Handler;
import android.os.Looper;
import java.io.InputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.Locale;
import org.lsposed.hiddenapibypass.HiddenApiBypass;

/** AACP session; setting writes are validated by the caller. No Root acquisition. */
final class AapProbe {
    private static final int TYPE_L2CAP = 3;
    private static final int AAP_PSM = 0x1001;
    interface Logger { void write(String message); }
    enum Failure { COMPATIBILITY_REQUIRED, OTHER }
    interface Listener { void ready(); void packet(byte[] data); void ended(); default void failure(Failure failure){} default void diagnostic(String detail, boolean transientIo){} }
    private final BluetoothDevice device;
    private final Logger logger;
    private final Handler timer = new Handler(Looper.getMainLooper());
    private volatile BluetoothSocket socket;
    private volatile boolean running;
    private volatile boolean stopped;
    private volatile long initialConnectDelayMs;
    private final Object delayLock = new Object();
    private Listener listener;
    private String detail = "蓝牙接口初始化失败";
    private boolean transientIo;
    private Failure lastFailure=Failure.OTHER;
    private final java.util.concurrent.ExecutorService writer=java.util.concurrent.Executors.newSingleThreadExecutor();

    AapProbe(BluetoothDevice device, Logger logger) { this.device = device; this.logger = logger; }
    AapProbe(BluetoothDevice device, Logger logger, Listener listener) {
        this(device, logger); this.listener = listener;
    }
    private boolean sendOn(BluetoothSocket expected,byte[] packet) {
        return sendOn(expected,packet,() -> true);
    }
    private synchronized boolean sendOn(BluetoothSocket expected,byte[] packet,java.util.function.BooleanSupplier allowed) {
        try {
            if (stopped || expected == null || socket != expected || !expected.isConnected()) return false;
            if (!allowed.getAsBoolean()) return false;
            expected.getOutputStream().write(packet);
            expected.getOutputStream().flush();
            return true;
        } catch (Exception error) { logger.write("AAP_SEND_FAILED " + describe(error)); return false; }
    }
    private void schedule(BluetoothSocket expected,byte[] packet,long delay) {
        timer.postAtTime(() -> {
            enqueue(expected,packet,sent -> {
                if(sent)logger.write("AAP_STATE_REQUEST opcode="+(packet[4]&255));
            });
        },expected,android.os.SystemClock.uptimeMillis()+delay);
    }
    private void enqueue(BluetoothSocket expected,byte[] packet,java.util.function.Consumer<Boolean> result) {
        enqueue(expected,packet,() -> true,result);
    }
    private void enqueue(BluetoothSocket expected,byte[] packet,java.util.function.BooleanSupplier allowed,java.util.function.Consumer<Boolean> result) {
        try {writer.execute(() -> result.accept(sendOn(expected,packet,allowed)));}
        catch(java.util.concurrent.RejectedExecutionException closed) {result.accept(false);}
    }
    void sendPacketAsync(byte[] packet,java.util.function.Consumer<Boolean> result) {
        enqueue(socket,packet,result);
    }
    void sendPacketAsync(byte[] packet,java.util.function.BooleanSupplier allowed,java.util.function.Consumer<Boolean> result) {
        enqueue(socket,packet,allowed,result);
    }
    void requestState() {
        BluetoothSocket expected=socket;
        if(expected!=null)schedule(expected,AapPackets.notifications(),300);
    }
    boolean isRunning() { return running; }
    void setInitialConnectDelayMs(long delayMs) { initialConnectDelayMs = Math.max(0L, delayMs); }

    void start() {
        lastFailure=Failure.OTHER;
        running = true;
        new Thread(new Runnable() {
            @Override public void run() {
                boolean received=false;
                try {
                    logger.write(listener == null
                        ? "AAP_PROBE_START：只尝试控制通道与标准会话订阅，不写入音频所有权。"
                        : "AAP_SESSION_START：自动交接服务控制通道。");
                    try {
                        boolean accessible = HiddenApiBypass.addHiddenApiExemptions(
                                "Landroid/bluetooth/BluetoothDevice;",
                                "Landroid/bluetooth/BluetoothSocket;");
                        logger.write("AAP_APP_LOCAL_API_ACCESS=" + accessible + "（仅测试应用进程）");
                    } catch (LinkageError error) {
                        logger.write("AAP_APP_LOCAL_API_FAILED：" + error.getClass().getSimpleName() + ": " + error.getMessage());
                        return;
                    }
                    long delayMs = initialConnectDelayMs;
                    if (delayMs > 0 && !stopped) {
                        logger.write("AAP_CONNECT_DELAY ms=" + delayMs);
                        synchronized (delayLock) {
                            long endAt = System.currentTimeMillis() + delayMs;
                            while (!stopped) {
                                long remain = endAt - System.currentTimeMillis();
                                if (remain <= 0) break;
                                try { delayLock.wait(remain); }
                                catch (InterruptedException ignored) { break; }
                            }
                        }
                    }
                    if (!stopped) received = attempt(false);
                    if (!received && !stopped) received=attempt(true);
                } finally {
                    running = false;
                    writer.shutdownNow();
                    logger.write("AAP_PROBE_END：通道结果不等于原生自动切换已实现。");
                    if (listener != null) {
                        if (!received && !stopped) listener.diagnostic(detail, transientIo);
                        listener.failure(received || stopped?Failure.OTHER:lastFailure);
                        listener.ended();
                    }
                }
            }
        }, "AAPProtocolProbe").start();
    }

    void stop() {
        stopped = true;
        synchronized (delayLock) { delayLock.notifyAll(); }
        timer.removeCallbacksAndMessages(null);
        close(socket);
        writer.shutdownNow();
    }

    private boolean attempt(boolean secure) {
        final String mode = secure ? "secure" : "insecure";
        transientIo = false;
        detail = "无法创建蓝牙通道";
        final BluetoothSocket current;
        try {
            current = createSocket(secure);
        } catch (Exception error) {
            if(classifyFailure(error)==Failure.COMPATIBILITY_REQUIRED)lastFailure=Failure.COMPATIBILITY_REQUIRED;
            recordFailure(error);
            logger.write("AAP_FACTORY_FAILED " + mode + "：" + describe(error));
            return false;
        }
        socket = current;
        final Runnable deadline = new Runnable() {
            @Override public void run() {
                logger.write("AAP_SESSION_DEADLINE " + mode + "：探测窗口结束。");
                close(current);
            }
        };
        timer.postDelayed(deadline, 20000);
        int packets = 0;
        boolean handshakeResponse = false;
        try {
            logger.write("AAP_CONNECT_BEGIN " + mode + " PSM=0x1001");
            detail = "蓝牙通道连接失败";
            current.connect();
            detail = "初始化写入失败";
            logger.write("AAP_SOCKET_CONNECTED " + mode);
            // Repeat only initialization, following pinned LibrePods. Never request keys here.
            for(AapPackets.Step step:AapPackets.initialization()) {
                if(step.delayMs==0) {
                    if(!sendOn(current,step.packet))throw new java.io.IOException("AACP initialization write failed");
                } else schedule(current,step.packet,step.delayMs);
            }
            logger.write("AAP_HANDSHAKE_SENT：等待耳机回应。");
            detail = "未收到握手回应";
            transientIo = true;
            byte[] buffer = new byte[65535];
            InputStream input = current.getInputStream();
            while (!stopped) {
                int length = input.read(buffer);
                if (length < 0) break;
                if (length < 4) continue;
                packets++;
                byte[] packet=AapPackets.normalize(java.util.Arrays.copyOf(buffer,length));
                length=packet.length;
                System.arraycopy(packet,0,buffer,0,length);
                int type = le16(buffer, 0);
                if (type == 1) {
                    if (!handshakeResponse) {
                        timer.removeCallbacks(deadline);
                        if (listener == null) timer.postDelayed(deadline, 90000);
                        else {
                            listener.ready();
                        }
                    }
                    handshakeResponse = true;
                    logger.write("AAP_CONNECT_RESPONSE len=" + length);
                } else if (type == 4 && length >= 6) {
                    int command = le16(buffer, 4);
                    if (command == 0x1d) {
                        logger.write(String.format(Locale.ROOT,
                            "AAP_INFORMATION opcode=0x%04X len=%d",command,length));
                        AirPodsInformation information=AirPodsInformation.parse(
                            java.util.Arrays.copyOf(buffer,length));
                        if (information==null) logger.write("AAP_MODEL unknown-layout");
                        else {
                            logger.write("AAP_MODEL " + information.modelNumber);
                            if (!information.version1.isEmpty() || !information.version2.isEmpty())
                                logger.write("AAP_FIRMWARE version1=" + information.version1
                                    + " version2=" + information.version2);
                        }
                    }
                    if (packets <= 15 || command == 0x10 || command == 0x11 || command == 0x2e || command == 0x0e) {
                        logger.write(String.format(Locale.ROOT, "AAP_MESSAGE opcode=0x%04X len=%d", command, length));
                    }
                    if(command==9 && length==11)logger.write("AAP_SETTING_REPORT id="+(buffer[6]&255)
                        +" value="+(buffer[7]&255)+" scalar="+(buffer[8]==0&&buffer[9]==0&&buffer[10]==0));
                    if(command==4)logger.write("AAP_BATTERY_REPORT len="+length+" count="+(length>6?(buffer[6]&255):-1));
                    if (command == 9 && length >= 8 && (buffer[6] & 255) == 6) {
                        logger.write("AAP_OWNERSHIP_EVENT value=" + (buffer[7] & 255));
                    }
                    if (command == 0x11 || command == 0x2e) {
                        StringBuilder hex = new StringBuilder(length * 2);
                        for (int i = 0; i < length; i++) hex.append(String.format(Locale.ROOT, "%02x", buffer[i] & 255));
                        logger.write((command == 0x11 ? "AAP_ROUTING_WIRE " : "AAP_HOSTS_WIRE ") + hex);
                        String content = new String(buffer, 6, length - 6, java.nio.charset.StandardCharsets.ISO_8859_1);
                        if (content.contains("SetOwnershipToFalse")) logger.write("AAP_ROUTING_EVENT：收到 SetOwnershipToFalse 交接请求。");
                    }
                } else if (packets <= 15) logger.write("AAP_PACKET type=" + type + " len=" + length);
                if (listener != null) listener.packet(java.util.Arrays.copyOf(buffer, length));
            }
        } catch (Exception error) {
            if(classifyFailure(error)==Failure.COMPATIBILITY_REQUIRED)lastFailure=Failure.COMPATIBILITY_REQUIRED;
            recordFailure(error);
            logger.write("AAP_SESSION_RESULT " + mode + "：" + describe(error));
        } finally {
            timer.removeCallbacks(deadline);
            timer.removeCallbacksAndMessages(current);
            close(current);
            if (socket == current) socket = null;
            logger.write("AAP_SUMMARY " + mode + " packets=" + packets + " handshakeResponse=" + handshakeResponse);
        }
        return handshakeResponse;
    }

    private BluetoothSocket createSocket(boolean secure) throws Exception {
        String methodName = secure ? "createL2capSocket" : "createInsecureL2capSocket";
        try {
            Method factory = BluetoothDevice.class.getDeclaredMethod(methodName, int.class);
            logger.write("AAP_FACTORY_FOUND：" + methodName);
            return (BluetoothSocket) factory.invoke(device, AAP_PSM);
        } catch (NoSuchMethodException missing) {
            BluetoothSocket fallback = createSocketViaConstructor(secure);
            if (fallback != null) {
                logger.write("AAP_FACTORY_FALLBACK " + (secure ? "secure" : "insecure") + "：BluetoothSocket 隐藏构造器");
                return fallback;
            }
            throw missing;
        }
    }

    private BluetoothSocket createSocketViaConstructor(boolean secure) throws Exception {
        Class<?> parcelUuidClass;
        Object uuid;
        try {
            parcelUuidClass = Class.forName("android.os.ParcelUuid");
            uuid = parcelUuidClass.getMethod("fromString", String.class).invoke(null, AapPackets.AAP_UUID);
        } catch (Throwable ignored) {
            return null;
        }
        Class<?> adapterClass = null;
        Object adapter = null;
        try {
            adapterClass = Class.forName("android.bluetooth.BluetoothAdapter");
            adapter = adapterClass.getMethod("getDefaultAdapter").invoke(null);
        } catch (Throwable ignored) {}
        Class<?>[][] signatures = {
            adapterClass != null && adapter != null
                ? new Class<?>[]{adapterClass, BluetoothDevice.class, int.class, boolean.class, boolean.class, int.class, parcelUuidClass}
                : null,
            new Class<?>[]{BluetoothDevice.class, int.class, boolean.class, boolean.class, int.class, parcelUuidClass},
            new Class<?>[]{BluetoothDevice.class, int.class, int.class, boolean.class, boolean.class, int.class, parcelUuidClass},
            new Class<?>[]{int.class, boolean.class, boolean.class, BluetoothDevice.class, int.class, parcelUuidClass},
            new Class<?>[]{int.class, int.class, boolean.class, boolean.class, BluetoothDevice.class, int.class, parcelUuidClass},
        };
        Object[][] arguments = {
            adapter != null ? new Object[]{adapter, device, TYPE_L2CAP, secure, secure, AAP_PSM, uuid} : null,
            new Object[]{device, TYPE_L2CAP, secure, secure, AAP_PSM, uuid},
            new Object[]{device, TYPE_L2CAP, -1, secure, secure, AAP_PSM, uuid},
            new Object[]{TYPE_L2CAP, secure, secure, device, AAP_PSM, uuid},
            new Object[]{TYPE_L2CAP, -1, secure, secure, device, AAP_PSM, uuid},
        };
        for (int i = 0; i < signatures.length; i++) {
            if (signatures[i] == null) continue;
            try {
                Constructor<BluetoothSocket> ctor = BluetoothSocket.class.getDeclaredConstructor(signatures[i]);
                ctor.setAccessible(true);
                return ctor.newInstance(arguments[i]);
            } catch (NoSuchMethodException ignored) {
            }
        }
        return null;
    }

    private void recordFailure(Exception error) {
        Throwable cause = error instanceof InvocationTargetException
                ? ((InvocationTargetException) error).getTargetException() : error;
        transientIo = cause instanceof java.io.IOException && lastFailure == Failure.OTHER;
        if (cause instanceof SecurityException) detail = "蓝牙权限被拒绝";
        else detail += "（" + cause.getClass().getSimpleName() + "）";
    }

    private static int le16(byte[] bytes, int offset) { return (bytes[offset] & 255) | ((bytes[offset + 1] & 255) << 8); }
    static Failure classifyFailure(Exception error) {
        Throwable cause=error instanceof InvocationTargetException?((InvocationTargetException)error).getTargetException():error;
        if(!(cause instanceof java.io.IOException))return Failure.OTHER;
        String message=String.valueOf(cause.getMessage()).toLowerCase(Locale.ROOT);
        return java.util.regex.Pattern.compile("(?<![a-z0-9_])(?:eprotonosupport|eopnotsupp|protocol not supported|operation not supported)(?![a-z0-9_])")
            .matcher(message).find()
            ?Failure.COMPATIBILITY_REQUIRED:Failure.OTHER;
    }
    private static void close(BluetoothSocket socket) {
        if (socket != null) try { socket.close(); } catch (Exception ignored) { }
    }
    private static String describe(Exception error) {
        Throwable cause = error instanceof InvocationTargetException ? ((InvocationTargetException) error).getTargetException() : error;
        return cause.getClass().getSimpleName() + ": " + cause.getMessage();
    }
}
