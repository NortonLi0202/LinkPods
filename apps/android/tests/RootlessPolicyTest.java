package local.airpods.handoffprobe;

public class RootlessPolicyTest {
    static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        RootlessPolicy p = new RootlessPolicy();
        for (long t = 0; t < 4000000; t += 40000) {
            check(!p.request(t, false, true));
            check(!p.request(t, true, false));
            check(p.request(t, true, true));
            check(!p.release(t, true, true));
            p.profile(t+500, true);
            check(!p.release(t+1000, false, true));
            check(!p.release(t+2000, true, false));
            check(p.release(t+16000, true, true));
            check(!p.release(t+16001, true, true));
            p.profile(t+16500, false);
            check(!p.request(t+17000, true, true));
            check(p.request(t+18500, true, true));
            p.rejected();
            p.profile(t+20000, true);
            check(!p.release(t+21000, true, true));
        }
        p.reset();
        check(p.request(5000000, true, true));
        p.profile(5007000, true);
        check(!p.release(5008000, true, true));
        System.out.println("100 simulated policy cycles passed");
    }
}
