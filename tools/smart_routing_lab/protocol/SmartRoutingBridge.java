package local.airpods.handoffprobe;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Host-only JSON-lines bridge exposing LinkPods production protocol and policy classes
 * to Python tools/smart_routing_lab without duplicating Java logic.
 */
public final class SmartRoutingBridge {
    private static final class Session {
        final RoutingPolicy routing = new RoutingPolicy();
        final PeerRoutingPolicy peer = new PeerRoutingPolicy();
        final AudioLinkPolicy audio = new AudioLinkPolicy();
        final RootlessPolicy rootless = new RootlessPolicy();
        final EarDetectionPolicy ear = new EarDetectionPolicy();
    }

    private static final Map<String, Session> SESSIONS = new HashMap<>();

    private static Session session(String id) {
        return SESSIONS.computeIfAbsent(id, k -> new Session());
    }

    public static void main(String[] args) throws Exception {
        BufferedReader reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        while ((line = reader.readLine()) != null) {
            if (line.isEmpty()) continue;
            try {
                System.out.println(dispatch(line));
            } catch (Throwable error) {
                System.out.println("{\"ok\":false,\"error\":" + jsonString(error.getClass().getSimpleName() + ": " + error.getMessage()) + "}");
            }
            System.out.flush();
        }
    }

    private static String dispatch(String line) {
        String[] parts = line.split("\t", -1);
        String cmd = parts[0];
        switch (cmd) {
            case "PING":
                return "{\"ok\":true,\"result\":\"PONG\"}";
            case "RESET_SESSION": {
                SESSIONS.put(parts[1], new Session());
                return "{\"ok\":true}";
            }
            case "INIT_STEPS": {
                AapPackets.Step[] steps = AapPackets.initialization();
                StringBuilder sb = new StringBuilder("{\"ok\":true,\"steps\":[");
                for (int i = 0; i < steps.length; i++) {
                    if (i > 0) sb.append(',');
                    sb.append("{\"delay_ms\":").append(steps[i].delayMs)
                      .append(",\"hex\":").append(jsonString(toHex(steps[i].packet))).append('}');
                }
                sb.append("]}");
                return sb.toString();
            }
            case "NORMALIZE": {
                byte[] norm = AapPackets.normalize(fromHex(parts[1]));
                return "{\"ok\":true,\"hex\":" + jsonString(toHex(norm)) + "}";
            }
            case "ENCODE_OWNERSHIP": {
                boolean own = Boolean.parseBoolean(parts[1]);
                return "{\"ok\":true,\"hex\":" + jsonString(toHex(RoutingPackets.ownership(own))) + "}";
            }
            case "ENCODE_ANNOUNCE": {
                return "{\"ok\":true,\"hex\":" + jsonString(toHex(RoutingPackets.announce(parts[1], parts[2]))) + "}";
            }
            case "ENCODE_MEDIA": {
                boolean streaming = Boolean.parseBoolean(parts[3]);
                return "{\"ok\":true,\"hex\":" + jsonString(toHex(RoutingPackets.mediaInformation(parts[1], parts[2], streaming))) + "}";
            }
            case "ENCODE_HIJACK": {
                boolean showNearby = Boolean.parseBoolean(parts[3]);
                byte[] pkt = showNearby
                    ? RoutingPackets.showNearbyUi(parts[1], parts[2])
                    : RoutingPackets.hijack(parts[1], parts[2]);
                return "{\"ok\":true,\"hex\":" + jsonString(toHex(pkt)) + "}";
            }
            case "DECODE_SMART_ROUTING": {
                byte[] wire = fromHex(parts[1]);
                SmartRouting.Message msg = SmartRouting.decode(wire);
                if (msg == null) return "{\"ok\":true,\"decoded\":null}";
                return "{\"ok\":true,\"decoded\":{\"sender\":" + jsonString(msg.sender)
                    + ",\"fields\":" + jsonValue(msg.fields) + "}}";
            }
            case "PARSE_OWNERSHIP": {
                byte[] wire = fromHex(parts[1]);
                Boolean owns = RoutingPackets.ownershipEvent(wire, wire.length);
                return "{\"ok\":true,\"owns\":" + (owns == null ? "null" : owns.toString()) + "}";
            }
            case "PARSE_CONNECTED": {
                byte[] wire = fromHex(parts[1]);
                List<String> list = RoutingPackets.connectedDevices(wire, wire.length);
                return "{\"ok\":true,\"devices\":" + jsonValue(list) + "}";
            }
            case "PARSE_AUDIO_SOURCE": {
                byte[] wire = fromHex(parts[1]);
                String mac = RoutingPackets.audioSourceMac(wire);
                int type = (mac != null && wire.length >= 13) ? (wire[12] & 255) : -1;
                return "{\"ok\":true,\"mac\":" + jsonValue(mac) + ",\"source_type\":" + type + "}";
            }
            case "PARSE_EAR": {
                byte[] wire = fromHex(parts[1]);
                int[] ear = EarDetectionPolicy.parse(wire);
                if (ear == null) return "{\"ok\":true,\"ear\":null}";
                return "{\"ok\":true,\"ear\":[" + ear[0] + "," + ear[1] + "]}";
            }
            case "CHOOSE_PEER": {
                DeviceConfig cfg = DeviceConfig.create(parts[1], parts[2], parts[3]);
                boolean complete = Boolean.parseBoolean(parts[4]);
                List<String> candidates = new ArrayList<>();
                if (parts.length > 5 && !parts[5].isEmpty()) {
                    for (String mac : parts[5].split(",")) {
                        if (!mac.isEmpty()) candidates.add(mac);
                    }
                }
                String chosen = DeviceConfig.choosePeer(candidates, cfg, complete);
                return "{\"ok\":true,\"peer\":" + jsonString(chosen) + "}";
            }
            // Stateful policy delegation
            case "ROUTING_ON_PLAYBACK": {
                Session s = session(parts[1]);
                RoutingPolicy.Action act = s.routing.onPlayback(parts[2], Integer.parseInt(parts[3]), Boolean.parseBoolean(parts[4]));
                return "{\"ok\":true,\"action\":" + jsonString(act.name())
                    + ",\"has_playback\":" + s.routing.hasPlayback()
                    + ",\"pending\":" + s.routing.isPending() + "}";
            }
            case "ROUTING_EVAL_TAKE": {
                Session s = session(parts[1]);
                RoutingPolicy.TakeDecision dec = s.routing.evaluateTake(
                    Boolean.parseBoolean(parts[2]), Boolean.parseBoolean(parts[3]), Boolean.parseBoolean(parts[4]));
                return "{\"ok\":true,\"decision\":" + jsonString(dec.name()) + ",\"pending\":" + s.routing.isPending() + "}";
            }
            case "ROUTING_ON_REMOTE": {
                Session s = session(parts[1]);
                RoutingPolicy.Action act = s.routing.onRemoteRequest();
                return "{\"ok\":true,\"action\":" + jsonString(act.name()) + "}";
            }
            case "ROUTING_NEEDS_CLAIM": {
                Session s = session(parts[1]);
                boolean needs = s.routing.needsClaim(Boolean.parseBoolean(parts[2]), Boolean.parseBoolean(parts[3]));
                return "{\"ok\":true,\"needs_claim\":" + needs + "}";
            }
            case "ROUTING_CLEAR_PENDING": {
                Session s = session(parts[1]);
                s.routing.clearPendingTake();
                return "{\"ok\":true}";
            }
            case "ROUTING_RESET": {
                Session s = session(parts[1]);
                s.routing.reset();
                return "{\"ok\":true}";
            }
            case "PEER_RECEIVE_WIRE": {
                Session s = session(parts[1]);
                byte[] wire = fromHex(parts[2]);
                boolean localActive = Boolean.parseBoolean(parts[3]);
                SmartRouting.Message msg = SmartRouting.decode(wire);
                if (msg == null) return "{\"ok\":true,\"decoded\":false,\"yield\":false}";
                boolean yield = s.peer.receive(msg.fields, localActive);
                return "{\"ok\":true,\"decoded\":true,\"sender\":" + jsonString(msg.sender)
                    + ",\"yield\":" + yield + ",\"fields\":" + jsonValue(msg.fields) + "}";
            }
            case "PEER_RESET": {
                session(parts[1]).peer.reset();
                return "{\"ok\":true}";
            }
            case "AUDIO_WANT": {
                Session s = session(parts[1]);
                AudioLinkPolicy.Action act = s.audio.want(Boolean.parseBoolean(parts[2]), Integer.parseInt(parts[3]));
                return "{\"ok\":true,\"action\":" + jsonString(act.name())
                    + ",\"wanted\":" + s.audio.isWanted() + ",\"yielded\":" + s.audio.isYielded() + "}";
            }
            case "AUDIO_UPDATE": {
                Session s = session(parts[1]);
                AudioLinkPolicy.Action act = s.audio.update(Integer.parseInt(parts[2]));
                return "{\"ok\":true,\"action\":" + jsonString(act.name())
                    + ",\"wanted\":" + s.audio.isWanted() + ",\"yielded\":" + s.audio.isYielded() + "}";
            }
            case "AUDIO_RESET": {
                session(parts[1]).audio.reset();
                return "{\"ok\":true}";
            }
            case "ROOTLESS_REQUEST": {
                Session s = session(parts[1]);
                boolean ok = s.rootless.request(Long.parseLong(parts[2]), Boolean.parseBoolean(parts[3]), Boolean.parseBoolean(parts[4]));
                return "{\"ok\":true,\"allowed\":" + ok + "}";
            }
            case "ROOTLESS_PROFILE": {
                Session s = session(parts[1]);
                s.rootless.profile(Long.parseLong(parts[2]), Boolean.parseBoolean(parts[3]));
                return "{\"ok\":true}";
            }
            case "ROOTLESS_RELEASE": {
                Session s = session(parts[1]);
                boolean ok = s.rootless.release(Long.parseLong(parts[2]), Boolean.parseBoolean(parts[3]), Boolean.parseBoolean(parts[4]));
                return "{\"ok\":true,\"allowed\":" + ok + "}";
            }
            case "ROOTLESS_REJECTED": {
                session(parts[1]).rootless.rejected();
                return "{\"ok\":true}";
            }
            case "ROOTLESS_RESET": {
                session(parts[1]).rootless.reset();
                return "{\"ok\":true}";
            }
            case "EAR_REPORT": {
                Session s = session(parts[1]);
                EarDetectionPolicy.Action act = s.ear.onReport(
                    Integer.parseInt(parts[2]), Integer.parseInt(parts[3]),
                    Boolean.parseBoolean(parts[4]), Boolean.parseBoolean(parts[5]),
                    Boolean.parseBoolean(parts[6]), Long.parseLong(parts[7]));
                return "{\"ok\":true,\"action\":" + jsonString(act.name()) + "}";
            }
            case "EAR_EXTERNAL_PLAY": {
                session(parts[1]).ear.onExternalPlaybackStarted();
                return "{\"ok\":true}";
            }
            case "EAR_RESET": {
                session(parts[1]).ear.reset();
                return "{\"ok\":true}";
            }
            default:
                return "{\"ok\":false,\"error\":" + jsonString("Unknown command: " + cmd) + "}";
        }
    }

    private static byte[] fromHex(String hex) {
        if (hex.isEmpty()) return new byte[0];
        if ((hex.length() & 1) != 0) throw new IllegalArgumentException("Odd hex length");
        byte[] out = new byte[hex.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(hex.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    private static String toHex(byte[] data) {
        if (data == null) return "";
        StringBuilder sb = new StringBuilder(data.length * 2);
        for (byte b : data) sb.append(String.format(Locale.ROOT, "%02x", b & 255));
        return sb.toString();
    }

    private static String jsonString(String value) {
        if (value == null) return "null";
        StringBuilder sb = new StringBuilder(value.length() + 2);
        sb.append('"');
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\b': sb.append("\\b"); break;
                case '\f': sb.append("\\f"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(String.format(Locale.ROOT, "\\u%04x", (int) c));
                    else sb.append(c);
            }
        }
        sb.append('"');
        return sb.toString();
    }

    private static String jsonValue(Object v) {
        if (v == null) return "null";
        if (v instanceof Boolean || v instanceof Number) return v.toString();
        if (v instanceof String) return jsonString((String) v);
        if (v instanceof byte[]) return jsonString("hex:" + toHex((byte[]) v));
        if (v instanceof List<?>) {
            StringBuilder sb = new StringBuilder("[");
            List<?> list = (List<?>) v;
            for (int i = 0; i < list.size(); i++) {
                if (i > 0) sb.append(',');
                sb.append(jsonValue(list.get(i)));
            }
            sb.append(']');
            return sb.toString();
        }
        if (v instanceof Map<?, ?>) {
            StringBuilder sb = new StringBuilder("{");
            boolean first = true;
            for (Map.Entry<?, ?> e : ((Map<?, ?>) v).entrySet()) {
                if (!first) sb.append(',');
                first = false;
                sb.append(jsonString(String.valueOf(e.getKey()))).append(':').append(jsonValue(e.getValue()));
            }
            sb.append('}');
            return sb.toString();
        }
        return jsonString(String.valueOf(v));
    }
}
