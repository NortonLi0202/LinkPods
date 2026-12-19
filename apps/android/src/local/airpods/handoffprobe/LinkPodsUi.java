package local.airpods.handoffprobe;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.media.AudioManager;
import android.os.Build;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.ArrayAdapter;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Consumer-first Halo UI for LinkPods.
 * Four-screen topology: Home -> Earbud Settings / Settings -> Developer Options (single dev gate),
 * plus Status & Device Picker bottom sheets and responsive tablet two-column / side-sheet adaptation.
 */
final class LinkPodsUi {
    static final class DeviceOption {
        final String name;
        final String subtitle;
        final String address;
        final boolean isAirPods;

        DeviceOption(String name, String subtitle, String address, boolean isAirPods) {
            this.name = name == null || name.trim().isEmpty() ? "未命名设备" : name;
            this.subtitle = subtitle == null ? "" : subtitle;
            this.address = address == null ? "" : address;
            this.isAirPods = isAirPods;
        }
    }

    interface Actions {
        void openBluetooth();
        void requestNearby();
        void openMediaAccess();
        void requestNotifications();
        void refreshDevices();
        void connectEarbuds();
        void enableHandoff();
        void disableHandoff();
        void manualHandoff();
        void stopConnection();
        void stopHandoff();
        void checkEnvironment();
        void prepareBridge();
        boolean setSetting(int id, int value);
        String deviceName();
        String connectionStatus();
        void runPrimaryAction(StatusSummary.PrimaryAction action);
        default void manualYield() {}
        default boolean isBleBatteryEnabled() { return false; }
        default void setBleBatteryEnabled(boolean enabled) {}
        default List<DeviceOption> bondedDevices() { return Collections.emptyList(); }
        default int selectedDeviceIndex() { return -1; }
        default void selectDevice(int index) {}
    }

    static final String HOME = "home";
    static final String EARBUD = "earbud";
    static final String GUIDE = "guide";
    static final String SETTINGS = "settings";
    static final String DEVELOPER = "developer";

    private final Activity activity;
    private final Actions actions;
    private final AudioManager audio;
    private final UiTheme t;
    private final boolean tablet;
    private final int screenWidthDp;

    final TextView environmentStatus;
    final TextView logOutput;

    // Persistent root layers
    private FrameLayout root;
    private LinearLayout topBar;
    private View topBarBg;
    private View topBarDivider;
    private LinearLayout compactHeader;
    private TextView compactName;
    private TextView compactBattery;
    private ScrollView homeScroll;
    private LinearLayout homeContainer;
    private View pageScrim;
    private FrameLayout overlayHost;
    private View sheetScrim;
    private FrameLayout sheetHost;
    private HaloViews.NoticePillView noticePill;

    // Home view refs
    private HaloViews.AuraView auraView;
    private FrameLayout artStage;
    private LinearLayout pro3Artwork;
    private HaloIcons.GenericBudsView genericArtwork;
    private PodModelView podModel;
    private TextView modelHint;
    private TextView heroName;
    private TextView heroModel;
    private LinearLayout setupCard;
    private LinearLayout liveHeroGroup;
    private LinearLayout statusPill;
    private View statusDot;
    private TextView statusText;
    private ValueAnimator dotPulseAnim;
    private BatteryCell leftCell;
    private BatteryCell rightCell;
    private BatteryCell caseCell;
    private TextView batteryHint;
    private TextView heroCta;

    private LinearLayout controlsColumn;
    private LinearLayout noiseCard;
    private TextView noiseChip;
    private PodControls.NoiseSelector noiseSelector;
    private TextView noiseInlineError;
    private boolean lastNoiseUnconfirmed;

    private LinearLayout handoffCard;
    private PodControls.GlassSwitch autoSwitchToggle;
    private HaloViews.AudioBridgeView audioBridge;
    private TextView bridgeCaption;
    private LinearLayout btnSwitchHere;
    private TextView btnSwitchHereText;
    private TextView btnYieldAway;
    private TextView keepLocalDesc;
    private PodControls.GlassSwitch keepLocalSwitch;

    private LinearLayout tilesGrid;
    private HaloViews.FeatureTileView tileConv;
    private HaloViews.FeatureTileView tilePvol;
    private HaloViews.FeatureTileView tileEar;
    private HaloViews.FeatureTileView tileMore;

    // Subpage stack (overlay views)
    private static final class PageEntry {
        final String id;
        final View view;
        final ScrollView scroll;
        PageEntry(String id, View view, ScrollView scroll) {
            this.id = id;
            this.view = view;
            this.scroll = scroll;
        }
    }
    private final ArrayList<PageEntry> pageStack = new ArrayList<>();
    private String currentSheet = "";

    // Earbud settings page refs
    private LinearLayout earbudOneBudRow;
    private PodControls.GlassSwitch earbudOneBudSwitch;
    private TextView earbudOneBudSub;
    private LinearLayout earbudSwipeRow;
    private PodControls.GlassSwitch earbudSwipeSwitch;
    private TextView earbudSwipeSub;
    private PodControls.GlassSwitch earbudAutoPauseSwitch;
    private PodControls.VolumeSlider localVolumeSlider;
    private TextView localVolumeValue;

    // Guide page refs
    private int guideTab;
    private TextView guideTabSetup;
    private TextView guideTabOho;
    private LinearLayout guideBodyHost;

    // Settings page refs
    private TextView settingsDeviceName;
    private TextView settingsDeviceSub;
    private LinearLayout settingsPermsCard;

    // Developer page refs
    private TextView devModelInfo;
    private TextView devAacp;
    private TextView devHandoff;
    private TextView devA2dp;
    private TextView devHeadset;
    private TextView devRoute;
    private TextView devSetupTitle, devSetupHint;
    private View devDelayBox;
    private TextView devCapability;
    private TextView devBridge;
    private TextView devMedia;
    private TextView devAutoStart;
    private LinearLayout devBridgeCard;
    private PodControls.GlassSwitch devBleSwitch;
    private View devTakeRow, devYieldRow;
    private PodControls.GlassSwitch syncOnlySwitch;
    private TextView autoSwitchDescription;
    private TextView devFallbackTitle;
    private PodControls.GlassSwitch devFallbackSwitch;
    private PodControls.VolumeSlider devIdleSlider;
    private TextView devIdleValue;
    private TextView devIdleHint;

    // Observed state
    private EarbudSnapshot snapshot;
    private SessionStatus sessionStatus;
    private BleBatteryPolicy.Snapshot bleSnapshot;
    private SamsungAudioSnapshot audioSnapshot;
    private ConnectionPolicy.Snapshot capabilities;
    private boolean mediaGranted;
    private Boolean btFlag;
    private Boolean mediaFlag;
    private Boolean notifFlag;
    private Boolean autoStartFlag;
    private Boolean autoStartSuppressedFlag;
    private StatusSummary currentSummary;
    private Integer lastLeft;
    private Integer lastRight;
    private Integer lastCase;
    private String target = "";
    private boolean playedEntrance;

    LinkPodsUi(Activity a, Spinner ignoredSpinner, Actions actions, String restoredPage) {
        activity = a;
        this.actions = actions;
        audio = a.getSystemService(AudioManager.class);
        t = UiTheme.of(a);
        screenWidthDp = a.getResources().getConfiguration().screenWidthDp;
        tablet = screenWidthDp >= 720;

        environmentStatus = monoText("Root 尚未检测；直连无需此项", 12, t.muted);
        environmentStatus.setLineSpacing(t.dpf(3), 1f);
        logOutput = monoText("", 12, t.muted);
        logOutput.setTextIsSelectable(true);
        logOutput.setLineSpacing(t.dpf(3), 1f);
        logOutput.setGravity(Gravity.TOP | Gravity.START);

        buildRoot();
        buildHome();
        activity.setContentView(root);
        root.requestApplyInsets();

        String normalized = normalize(restoredPage);
        if (EARBUD.equals(normalized)) {
            show(EARBUD, false);
        } else if (GUIDE.equals(normalized)) {
            show(GUIDE, false);
        } else if (SETTINGS.equals(normalized)) {
            show(SETTINGS, false);
        } else if (DEVELOPER.equals(normalized)) {
            show(SETTINGS, false);
            show(DEVELOPER, false);
        }
        playEntranceIfNeeded();
    }

    int dp(float value) { return t.dp(value); }

    String page() {
        return pageStack.isEmpty() ? HOME : pageStack.get(pageStack.size() - 1).id;
    }

    private static String normalize(String name) {
        if (EARBUD.equals(name)) return EARBUD;
        if (GUIDE.equals(name)) return GUIDE;
        if (SETTINGS.equals(name) || "设置与日志".equals(name)) return SETTINGS;
        if (DEVELOPER.equals(name) || "连接与诊断".equals(name)) return DEVELOPER;
        return HOME;
    }

    void showGuide(int tabIndex) {
        guideTab = tabIndex == 1 ? 1 : 0;
        if (GUIDE.equals(page())) {
            renderGuideTab();
            return;
        }
        show(GUIDE, true);
    }

    void show(String destination) {
        show(destination, true);
    }

    private void show(String destination, boolean animate) {
        String next = normalize(destination);
        if (HOME.equals(next)) {
            while (!pageStack.isEmpty()) popTopPage(false);
            return;
        }
        if (page().equals(next)) return;
        closeSheet();
        if (DEVELOPER.equals(next) && !SETTINGS.equals(page())) {
            pushPage(SETTINGS, false);
        }
        pushPage(next, animate);
    }

    void openDeveloperBridge() {
        closeSheet();
        if (!DEVELOPER.equals(page())) {
            show(DEVELOPER, true);
        }
        root.postDelayed(() -> {
            if (pageStack.isEmpty()) return;
            PageEntry top = pageStack.get(pageStack.size() - 1);
            if (!DEVELOPER.equals(top.id) || top.scroll == null || devBridgeCard == null) return;
            int y = Math.max(0, devBridgeCard.getTop() - dp(80));
            top.scroll.smoothScrollTo(0, y);
            pulseHighlight(devBridgeCard);
        }, 380);
    }

    void openDevicePicker() {
        openSheet("picker");
    }

    void showNotice(String message) {
        if (noticePill != null) noticePill.show(message);
    }

    boolean back() {
        if (!currentSheet.isEmpty()) {
            closeSheet();
            return true;
        }
        if (!pageStack.isEmpty()) {
            popTopPage(true);
            return true;
        }
        return false;
    }

    // ---------------------------------------------------------------- root shell

    private void buildRoot() {
        root = new FrameLayout(activity);
        root.setBackgroundColor(t.bg);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            android.graphics.Insets safe = insets.getInsets(
                    WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            v.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            return insets;
        });

        activity.getWindow().setStatusBarColor(t.bg);
        activity.getWindow().setNavigationBarColor(t.bg);
        WindowInsetsController bars = activity.getWindow().getDecorView().getWindowInsetsController();
        int lightMask = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
        if (bars != null) bars.setSystemBarsAppearance(t.dark ? 0 : lightMask, lightMask);

        homeScroll = new ScrollView(activity);
        homeScroll.setFillViewport(true);
        homeScroll.setClipToPadding(false);
        homeScroll.setVerticalScrollBarEnabled(false);
        root.addView(homeScroll, new FrameLayout.LayoutParams(-1, -1));

        // Floating top bar over home scroll
        FrameLayout topWrap = new FrameLayout(activity);
        topBarBg = new View(activity);
        topBarBg.setBackgroundColor(t.topBarSolid);
        topBarBg.setAlpha(0f);
        topWrap.addView(topBarBg, new FrameLayout.LayoutParams(-1, -1));

        topBarDivider = new View(activity);
        topBarDivider.setBackgroundColor(t.divider);
        topBarDivider.setAlpha(0f);
        topWrap.addView(topBarDivider, new FrameLayout.LayoutParams(-1, Math.max(1, dp(0.8f)), Gravity.BOTTOM));

        topBar = horizontal();
        topBar.setPadding(dp(tablet ? 28 : 20), 0, dp(8), 0);

        if (tablet) {
            TextView brand = text("LinkPods", 20, t.ink, 750);
            brand.setLetterSpacing(-0.01f);
            topBar.addView(brand, weight());
        } else {
            compactHeader = horizontal();
            compactHeader.setAlpha(0f);
            compactHeader.setTranslationY(dp(8));

            FrameLayout miniArt = new FrameLayout(activity);
            miniArt.setBackground(t.rounded(t.surfaceSubtle, 10));
            ImageView miniIcon = iconView(HaloIcons.Kind.BUDS, t.muted, 18);
            miniArt.addView(miniIcon, new FrameLayout.LayoutParams(dp(18), dp(18), Gravity.CENTER));
            LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(dp(30), dp(30));
            mp.rightMargin = dp(10);
            compactHeader.addView(miniArt, mp);

            LinearLayout cTexts = column();
            compactName = text(actions.deviceName(), 15.5f, t.ink, 650);
            compactName.setMaxLines(1);
            compactName.setEllipsize(TextUtils.TruncateAt.END);
            compactBattery = text("L -- · R -- · 盒 --", 12, t.muted, 400);
            compactBattery.setFontFeatureSettings("tnum");
            cTexts.addView(compactName);
            cTexts.addView(compactBattery);
            compactHeader.addView(cTexts, weight());
            topBar.addView(compactHeader, weight());
        }

        FrameLayout helpBtn = iconButton(HaloIcons.Kind.HELP, "使用指南", () -> showGuide(0));
        topBar.addView(helpBtn, new LinearLayout.LayoutParams(dp(48), dp(48)));
        FrameLayout gearBtn = iconButton(HaloIcons.Kind.GEAR, "设置", () -> show(SETTINGS));
        topBar.addView(gearBtn, new LinearLayout.LayoutParams(dp(48), dp(48)));
        topWrap.addView(topBar, new FrameLayout.LayoutParams(-1, -1));
        root.addView(topWrap, new FrameLayout.LayoutParams(-1, dp(56), Gravity.TOP));

        // Page scrim (used by tablet side sheet)
        pageScrim = new View(activity);
        pageScrim.setBackgroundColor(t.scrim);
        pageScrim.setAlpha(0f);
        pageScrim.setVisibility(View.GONE);
        pageScrim.setOnClickListener(v -> popTopPage(true));
        root.addView(pageScrim, new FrameLayout.LayoutParams(-1, -1));

        // Overlay pages host
        overlayHost = new FrameLayout(activity);
        root.addView(overlayHost, new FrameLayout.LayoutParams(-1, -1));

        // Bottom sheet scrim & host
        sheetScrim = new View(activity);
        sheetScrim.setBackgroundColor(t.scrim);
        sheetScrim.setAlpha(0f);
        sheetScrim.setVisibility(View.GONE);
        sheetScrim.setOnClickListener(v -> closeSheet());
        root.addView(sheetScrim, new FrameLayout.LayoutParams(-1, -1));

        sheetHost = new FrameLayout(activity);
        sheetHost.setVisibility(View.GONE);
        root.addView(sheetHost, new FrameLayout.LayoutParams(-1, -1));

        // Floating notice pill
        noticePill = new HaloViews.NoticePillView(activity, t);
        FrameLayout.LayoutParams np = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        np.bottomMargin = dp(28);
        np.leftMargin = dp(20);
        np.rightMargin = dp(20);
        root.addView(noticePill, np);

        if (!tablet) {
            homeScroll.setOnScrollChangeListener((v, sx, sy, osx, osy) -> applyCollapseProgress(sy));
        }
    }

    private void applyCollapseProgress(int scrollY) {
        if (tablet) return;
        float p = Math.max(0f, Math.min(1f, scrollY / t.dpf(160f)));
        float p2 = Math.max(0f, Math.min(1f, (scrollY - t.dpf(145f)) / t.dpf(58f)));
        if (artStage != null) {
            float scale = 1f - 0.28f * p;
            artStage.setScaleX(scale);
            artStage.setScaleY(scale);
            artStage.setAlpha(1f - 0.88f * p);
        }
        topBarBg.setAlpha(p2);
        topBarDivider.setAlpha(p2);
        if (compactHeader != null) {
            compactHeader.setAlpha(p2);
            compactHeader.setTranslationY((1f - p2) * t.dpf(8f));
        }
    }

    // ---------------------------------------------------------------- HOME

    private void buildHome() {
        FrameLayout wrapper = new FrameLayout(activity);
        homeScroll.addView(wrapper, new ScrollView.LayoutParams(-1, -2));

        int sidePad = dp(screenWidthDp < 400 ? 14 : tablet ? 28 : 20);
        homeContainer = column();
        homeContainer.setPadding(sidePad, dp(tablet ? 68 : 56), sidePad, dp(40));

        if (tablet) {
            LinearLayout split = horizontal();
            split.setGravity(Gravity.TOP);

            View heroCard = buildHeroStage(true);
            LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(dp(340), -2);
            hp.rightMargin = dp(24);
            split.addView(heroCard, hp);

            controlsColumn = buildControlsColumn();
            split.addView(controlsColumn, new LinearLayout.LayoutParams(0, -2, 1f));
            homeContainer.addView(split, new LinearLayout.LayoutParams(-1, -2));
            wrapper.addView(homeContainer, new FrameLayout.LayoutParams(-1, -2));
        } else {
            final int maxW = dp(620);
            LinearLayout bounded = new LinearLayout(activity) {
                @Override protected void onMeasure(int ws, int hs) {
                    int avail = MeasureSpec.getSize(ws);
                    super.onMeasure(MeasureSpec.makeMeasureSpec(Math.min(maxW, avail), MeasureSpec.EXACTLY), hs);
                }
            };
            bounded.setOrientation(LinearLayout.VERTICAL);
            bounded.setPadding(sidePad, dp(56), sidePad, dp(40));
            homeContainer = bounded;
            homeContainer.addView(buildHeroStage(false), new LinearLayout.LayoutParams(-1, -2));
            controlsColumn = buildControlsColumn();
            homeContainer.addView(controlsColumn, new LinearLayout.LayoutParams(-1, -2));
            wrapper.addView(homeContainer, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP | Gravity.CENTER_HORIZONTAL));
        }
    }

    private View buildHeroStage(boolean cardFramed) {
        FrameLayout stage = new FrameLayout(activity);
        if (cardFramed) {
            stage.setBackground(t.rounded(t.surface, UiTheme.SHEET_RADIUS_DP));
            stage.setClipToOutline(true);
        }

        auraView = new HaloViews.AuraView(activity, t);
        FrameLayout.LayoutParams ap = new FrameLayout.LayoutParams(dp(380), dp(340), Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        ap.topMargin = dp(cardFramed ? -12 : -28);
        stage.addView(auraView, ap);

        LinearLayout content = column();
        content.setGravity(Gravity.CENTER_HORIZONTAL);
        if (cardFramed) {
            content.setPadding(0, dp(18), 0, dp(24));
        } else {
            content.setPadding(0, dp(4), 0, dp(22));
        }

        // Artwork stage (full-bleed horizontal width on tablet for a grander 3D showcase)
        artStage = new FrameLayout(activity);
        artStage.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        int artH = dp(tablet ? 224 : 196);

        pro3Artwork = horizontal();
        pro3Artwork.setGravity(Gravity.CENTER);
        ImageView budsImg = drawableImage("lp_earbuds");
        ImageView caseImg = drawableImage("lp_case");
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, -1, 56f);
        bp.rightMargin = dp(6);
        pro3Artwork.addView(budsImg, bp);
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(0, Math.round(artH * 0.80f), 40f);
        pro3Artwork.addView(caseImg, cp);
        pro3Artwork.setVisibility(View.GONE);
        FrameLayout fallback = new FrameLayout(activity);
        fallback.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        fallback.addView(pro3Artwork, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));

        genericArtwork = new HaloIcons.GenericBudsView(activity, t);
        fallback.addView(genericArtwork, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        artStage.addView(fallback, new FrameLayout.LayoutParams(-1, -1));
        podModel = new PodModelView(activity, fallback);
        artStage.addView(podModel, new FrameLayout.LayoutParams(-1, -1));
        LinearLayout.LayoutParams artLp = new LinearLayout.LayoutParams(-1, artH);
        if (cardFramed) {
            artLp.leftMargin = dp(6);
            artLp.rightMargin = dp(6);
        }
        content.addView(artStage, artLp);

        modelHint = text("拖动旋转 · 点按复位", 11, t.ink3, 400);
        modelHint.setGravity(Gravity.CENTER);
        modelHint.setAlpha(0.75f);
        modelHint.setPadding(0, 0, 0, dp(2));
        modelHint.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        content.addView(modelHint, new LinearLayout.LayoutParams(-1, -2));
        podModel.setOnFirstDragListener(() -> {
            if (modelHint == null || modelHint.getVisibility() != View.VISIBLE) return;
            if (ValueAnimator.areAnimatorsEnabled()) {
                modelHint.animate().alpha(0f).setDuration(UiTheme.DUR_BASE)
                        .withEndAction(() -> modelHint.setVisibility(View.GONE)).start();
            } else {
                modelHint.setVisibility(View.GONE);
            }
        });

        LinearLayout lower = column();
        lower.setGravity(Gravity.CENTER_HORIZONTAL);
        if (cardFramed) {
            lower.setPadding(dp(20), 0, dp(20), 0);
        }

        heroName = text(actions.deviceName(), tablet ? 29 : 27, t.ink, 750);
        heroName.setGravity(Gravity.CENTER);
        heroName.setLetterSpacing(-0.014f);
        heroName.setMaxLines(2);
        heroName.setEllipsize(TextUtils.TruncateAt.END);
        heroName.setPadding(dp(8), dp(4), dp(8), 0);
        lower.addView(heroName, new LinearLayout.LayoutParams(-1, -2));

        heroModel = text("尚未连接", 13, t.muted, 400);
        heroModel.setGravity(Gravity.CENTER);
        heroModel.setPadding(dp(8), dp(3), dp(8), dp(14));
        lower.addView(heroModel, new LinearLayout.LayoutParams(-1, -2));

        // First-run setup card
        setupCard = column();
        setupCard.setBackground(t.rounded(cardFramed ? t.surfaceSubtle : t.surface, UiTheme.CARD_RADIUS_DP));
        setupCard.setPadding(dp(6), dp(6), dp(6), dp(6));
        setupCard.setVisibility(View.GONE);
        lower.addView(setupCard, new LinearLayout.LayoutParams(-1, -2));

        // Normal live hero group
        liveHeroGroup = column();
        liveHeroGroup.setGravity(Gravity.CENTER_HORIZONTAL);

        // Status pill
        statusPill = horizontal();
        statusPill.setMinimumHeight(dp(36));
        statusPill.setPadding(dp(14), dp(7), dp(10), dp(7));
        t.makeClickable(statusPill, cardFramed ? t.surfaceSubtle : t.surface, UiTheme.PILL_RADIUS_DP, () -> openSheet("status"));
        UiTheme.attachPressScale(statusPill, 0.97f);

        statusDot = new View(activity);
        statusDot.setBackground(t.oval(t.ink3));
        LinearLayout.LayoutParams dpLp = new LinearLayout.LayoutParams(dp(8), dp(8));
        dpLp.rightMargin = dp(8);
        statusPill.addView(statusDot, dpLp);

        statusText = text("正在检查状态", 14, t.ink, 560);
        statusText.setMaxLines(1);
        statusText.setEllipsize(TextUtils.TruncateAt.END);
        statusPill.addView(statusText);

        ImageView chev = iconView(HaloIcons.Kind.CHEVRON, t.ink3, 15);
        LinearLayout.LayoutParams chLp = new LinearLayout.LayoutParams(dp(15), dp(15));
        chLp.leftMargin = dp(4);
        statusPill.addView(chev, chLp);

        liveHeroGroup.addView(statusPill, new LinearLayout.LayoutParams(-2, -2));

        // 3 Battery rings
        LinearLayout batteryRow = horizontal();
        batteryRow.setGravity(Gravity.TOP);
        int cellBg = cardFramed ? t.surfaceSubtle : t.surface;
        leftCell = new BatteryCell("左耳", HaloIcons.Kind.BUD_L, cellBg);
        rightCell = new BatteryCell("右耳", HaloIcons.Kind.BUD_R, cellBg);
        caseCell = new BatteryCell("充电盒", HaloIcons.Kind.CASE, cellBg);
        addBatteryCell(batteryRow, leftCell, 0);
        addBatteryCell(batteryRow, rightCell, dp(8));
        addBatteryCell(batteryRow, caseCell, dp(8));
        LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(-1, -2);
        brLp.topMargin = dp(18);
        liveHeroGroup.addView(batteryRow, brLp);

        batteryHint = text("", 12, t.muted, 400);
        batteryHint.setGravity(Gravity.CENTER);
        batteryHint.setPadding(dp(8), dp(10), dp(8), 0);
        batteryHint.setVisibility(View.GONE);
        liveHeroGroup.addView(batteryHint, new LinearLayout.LayoutParams(-1, -2));

        heroCta = text("", 16, t.accentInk, 650);
        heroCta.setGravity(Gravity.CENTER);
        heroCta.setVisibility(View.GONE);
        t.makeClickable(heroCta, t.accent, UiTheme.PILL_RADIUS_DP, this::runHeroAction);
        UiTheme.attachPressScale(heroCta, 0.97f);
        LinearLayout.LayoutParams ctaLp = new LinearLayout.LayoutParams(-1, dp(52));
        ctaLp.topMargin = dp(16);
        liveHeroGroup.addView(heroCta, ctaLp);

        lower.addView(liveHeroGroup, new LinearLayout.LayoutParams(-1, -2));
        content.addView(lower, new LinearLayout.LayoutParams(-1, -2));
        stage.addView(content, new FrameLayout.LayoutParams(-1, -2));
        return stage;
    }

    private LinearLayout buildControlsColumn() {
        LinearLayout col = column();

        // 1. Noise Control card
        noiseCard = createCard();
        noiseCard.setPadding(dp(20), dp(18), dp(20), dp(18));
        LinearLayout nHead = horizontal();
        nHead.addView(text("噪声控制", 17, t.ink, 650), weight());
        noiseChip = chip("未连接");
        nHead.addView(noiseChip);
        noiseCard.addView(nHead, new LinearLayout.LayoutParams(-1, -2));

        noiseSelector = new PodControls.NoiseSelector(activity, t.dark, value -> submitEarbudSetting(EarbudCommands.LISTENING_MODE, value));
        LinearLayout.LayoutParams nsLp = new LinearLayout.LayoutParams(-1, dp(76));
        nsLp.topMargin = dp(14);
        noiseCard.addView(noiseSelector, nsLp);

        noiseInlineError = text("", 12, t.danger, 500);
        noiseInlineError.setPadding(dp(4), dp(10), dp(4), 0);
        noiseInlineError.setVisibility(View.GONE);
        noiseCard.addView(noiseInlineError, new LinearLayout.LayoutParams(-1, -2));
        col.addView(noiseCard, cardMargin());

        // 2. Auto Switch Device card
        handoffCard = createCard();
        handoffCard.setPadding(dp(20), dp(18), dp(20), dp(18));
        LinearLayout hHead = horizontal();
        LinearLayout hTitles = column();
        hTitles.addView(text("自动切换设备", 17, t.ink, 650));
        TextView hSub = text("本机播放时自动连过来，暂停后交回其他设备", 12, t.muted, 400);
        hSub.setPadding(0, dp(3), dp(8), 0);
        autoSwitchDescription = hSub;
        hTitles.addView(hSub);
        hHead.addView(hTitles, weight());

        autoSwitchToggle = new PodControls.GlassSwitch(activity, t.dark, "自动切换设备", v -> {
            if (v == 1) actions.enableHandoff();
            else actions.disableHandoff();
        });
        hHead.addView(autoSwitchToggle, new LinearLayout.LayoutParams(dp(58), dp(48)));
        handoffCard.addView(hHead, new LinearLayout.LayoutParams(-1, -2));

        audioBridge = new HaloViews.AudioBridgeView(activity, t);
        LinearLayout.LayoutParams abLp = new LinearLayout.LayoutParams(-1, dp(84));
        abLp.topMargin = dp(14);
        handoffCard.addView(audioBridge, abLp);

        bridgeCaption = text("未确认声音去向", 13, t.muted, 500);
        bridgeCaption.setGravity(Gravity.CENTER);
        bridgeCaption.setPadding(0, dp(2), 0, dp(14));
        handoffCard.addView(bridgeCaption, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout btnRow = horizontal();
        btnSwitchHere = horizontal();
        btnSwitchHere.setGravity(Gravity.CENTER);
        ImageView swapIc = iconView(HaloIcons.Kind.SWAP, t.accent, 17);
        LinearLayout.LayoutParams swLp = new LinearLayout.LayoutParams(dp(17), dp(17));
        swLp.rightMargin = dp(6);
        btnSwitchHere.addView(swapIc, swLp);
        btnSwitchHereText = text("切到本机", 15, t.accent, 620);
        btnSwitchHere.addView(btnSwitchHereText);
        t.makeClickable(btnSwitchHere, t.accentTint, UiTheme.PILL_RADIUS_DP, () -> actions.manualHandoff());
        UiTheme.attachPressScale(btnSwitchHere, 0.97f);
        LinearLayout.LayoutParams b1 = new LinearLayout.LayoutParams(0, dp(46), 1f);
        b1.rightMargin = dp(8);
        btnRow.addView(btnSwitchHere, b1);

        btnYieldAway = text("交给其他设备", 15, t.ink, 620);
        btnYieldAway.setGravity(Gravity.CENTER);
        t.makeClickable(btnYieldAway, t.surfaceSubtle, UiTheme.PILL_RADIUS_DP, () -> actions.manualYield());
        UiTheme.attachPressScale(btnYieldAway, 0.97f);
        btnRow.addView(btnYieldAway, new LinearLayout.LayoutParams(0, dp(46), 1f));
        handoffCard.addView(btnRow, new LinearLayout.LayoutParams(-1, -2));

        View subDiv = new View(activity);
        subDiv.setBackgroundColor(t.divider);
        LinearLayout.LayoutParams sdLp = new LinearLayout.LayoutParams(-1, Math.max(1, dp(0.8f)));
        sdLp.topMargin = dp(16);
        sdLp.bottomMargin = dp(12);
        handoffCard.addView(subDiv, sdLp);

        LinearLayout keepRow = horizontal();
        LinearLayout keepLabels = column();
        keepLabels.addView(text("锁定在本机", 15, t.ink, 500));
        keepLocalDesc = text("不被其他设备抢走声音", 12, t.muted, 400);
        keepLocalDesc.setPadding(0, dp(2), dp(8), 0);
        keepLabels.addView(keepLocalDesc);
        keepRow.addView(keepLabels, weight());

        keepLocalSwitch = new PodControls.GlassSwitch(activity, t.dark, "锁定在本机", v -> {
            HandoffService.setKeepLocal(activity, target, v == 1);
            bindKeepLocal();
        });
        keepRow.addView(keepLocalSwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));
        handoffCard.addView(keepRow, new LinearLayout.LayoutParams(-1, -2));
        col.addView(handoffCard, cardMargin());

        // 3. 2x2 Quick Feature Tiles
        tilesGrid = column();
        tileConv = new HaloViews.FeatureTileView(activity, t, HaloIcons.Kind.CONV, "对话感知", false,
                () -> toggleEarbudTile(EarbudCommands.CONVERSATION_AWARENESS));
        tilePvol = new HaloViews.FeatureTileView(activity, t, HaloIcons.Kind.PVOL, "个性化音量", false,
                () -> toggleEarbudTile(EarbudCommands.PERSONALIZED_VOLUME));
        tileEar = new HaloViews.FeatureTileView(activity, t, HaloIcons.Kind.EAR, "自动入耳检测", false,
                () -> toggleEarbudTile(EarbudCommands.EAR_DETECTION));
        tileMore = new HaloViews.FeatureTileView(activity, t, HaloIcons.Kind.MORE, "耳机设置", true,
                () -> show(EARBUD));
        layoutTiles(true, true, true);
        col.addView(tilesGrid, new LinearLayout.LayoutParams(-1, -2));

        return col;
    }

    private void layoutTiles(boolean showConv, boolean showPvol, boolean showEar) {
        tilesGrid.removeAllViews();
        ArrayList<View> visible = new ArrayList<>(4);
        if (showConv) visible.add(tileConv);
        if (showPvol) visible.add(tilePvol);
        if (showEar) visible.add(tileEar);
        visible.add(tileMore);

        for (int i = 0; i < visible.size(); i += 2) {
            LinearLayout row = horizontal();
            row.setGravity(Gravity.TOP);
            View left = visible.get(i);
            detach(left);
            LinearLayout.LayoutParams lp1 = new LinearLayout.LayoutParams(0, -2, 1f);
            lp1.rightMargin = dp(10);
            row.addView(left, lp1);

            if (i + 1 < visible.size()) {
                View right = visible.get(i + 1);
                detach(right);
                row.addView(right, new LinearLayout.LayoutParams(0, -2, 1f));
            } else {
                row.addView(new View(activity), new LinearLayout.LayoutParams(0, 1, 1f));
            }
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, -2);
            rp.bottomMargin = dp(10);
            tilesGrid.addView(row, rp);
        }
    }

    private void playEntranceIfNeeded() {
        if (playedEntrance || !ValueAnimator.areAnimatorsEnabled()) return;
        playedEntrance = true;
        View[] targets = {artStage, noiseCard, handoffCard, tilesGrid};
        for (int i = 0; i < targets.length; i++) {
            View v = targets[i];
            if (v == null || v.getVisibility() != View.VISIBLE) continue;
            v.setAlpha(0f);
            v.setTranslationY(dp(20));
            v.animate().alpha(1f).translationY(0f)
                    .setStartDelay(60L + i * 45L)
                    .setDuration(UiTheme.DUR_EMPH)
                    .setInterpolator(UiTheme.EASE_DECEL)
                    .start();
        }
    }

    // ---------------------------------------------------------------- SUBPAGES

    private void pushPage(String id, boolean animate) {
        ScrollView[] scrollOut = new ScrollView[1];
        View pageView = buildOverlayPage(id, scrollOut);
        FrameLayout.LayoutParams lp;
        if (tablet) {
            lp = new FrameLayout.LayoutParams(dp(440), -1, Gravity.END);
            pageView.setBackground(t.roundedLeft(t.bg, UiTheme.CARD_RADIUS_DP));
            pageView.setClipToOutline(true);
            pageView.setElevation(t.dpf(18f));
        } else {
            lp = new FrameLayout.LayoutParams(-1, -1);
            pageView.setBackgroundColor(t.bg);
        }

        View prev = pageStack.isEmpty() ? null : pageStack.get(pageStack.size() - 1).view;
        overlayHost.addView(pageView, lp);
        pageStack.add(new PageEntry(id, pageView, scrollOut[0]));

        rebindAllToCurrentViews();

        if (tablet) {
            pageScrim.setVisibility(View.VISIBLE);
            if (animate && ValueAnimator.areAnimatorsEnabled()) {
                pageScrim.animate().alpha(1f).setDuration(UiTheme.DUR_EMPH).start();
            } else {
                pageScrim.setAlpha(1f);
            }
        }

        if (animate && ValueAnimator.areAnimatorsEnabled()) {
            float startX = tablet ? t.dpf(440f) : activity.getResources().getDisplayMetrics().widthPixels;
            pageView.setTranslationX(startX);
            pageView.animate().translationX(0f)
                    .setDuration(UiTheme.DUR_EMPH)
                    .setInterpolator(UiTheme.EASE_DECEL)
                    .start();
            if (!tablet) {
                View under = prev != null ? prev : homeScroll;
                under.animate().translationX(-startX * 0.22f).alpha(0.88f)
                        .setDuration(UiTheme.DUR_EMPH)
                        .setInterpolator(UiTheme.EASE_DECEL)
                        .start();
            } else if (prev != null) {
                prev.animate().translationX(-t.dpf(20f)).alpha(0.92f)
                        .setDuration(UiTheme.DUR_EMPH).start();
            }
        }
    }

    private void popTopPage(boolean animate) {
        if (pageStack.isEmpty()) return;
        PageEntry removed = pageStack.remove(pageStack.size() - 1);
        clearRefsForPage(removed.id);
        View under = pageStack.isEmpty() ? (tablet ? null : homeScroll) : pageStack.get(pageStack.size() - 1).view;

        if (tablet && pageStack.isEmpty()) {
            if (animate && ValueAnimator.areAnimatorsEnabled()) {
                pageScrim.animate().alpha(0f).setDuration(UiTheme.DUR_EXIT)
                        .withEndAction(() -> pageScrim.setVisibility(View.GONE)).start();
            } else {
                pageScrim.setAlpha(0f);
                pageScrim.setVisibility(View.GONE);
            }
        }

        if (animate && ValueAnimator.areAnimatorsEnabled()) {
            float endX = tablet ? t.dpf(440f) : activity.getResources().getDisplayMetrics().widthPixels;
            removed.view.animate().translationX(endX)
                    .setDuration(UiTheme.DUR_EXIT)
                    .setInterpolator(UiTheme.EASE_ACCEL)
                    .withEndAction(() -> overlayHost.removeView(removed.view))
                    .start();
            if (under != null) {
                under.animate().translationX(0f).alpha(1f)
                        .setDuration(UiTheme.DUR_EXIT)
                        .setInterpolator(UiTheme.EASE_DECEL)
                        .start();
            }
        } else {
            overlayHost.removeView(removed.view);
            if (under != null) {
                under.setTranslationX(0f);
                under.setAlpha(1f);
            }
        }
        rebindAllToCurrentViews();
    }

    private void clearRefsForPage(String id) {
        if (EARBUD.equals(id)) {
            earbudOneBudRow = null;
            earbudOneBudSwitch = null;
            earbudOneBudSub = null;
            earbudSwipeRow = null;
            earbudSwipeSwitch = null;
            earbudSwipeSub = null;
            earbudAutoPauseSwitch = null;
            localVolumeSlider = null;
            localVolumeValue = null;
        } else if (GUIDE.equals(id)) {
            guideTabSetup = null;
            guideTabOho = null;
            guideBodyHost = null;
        } else if (SETTINGS.equals(id)) {
            settingsDeviceName = null;
            settingsDeviceSub = null;
            settingsPermsCard = null;
        } else if (DEVELOPER.equals(id)) {
            devModelInfo = null;
            devAacp = null;
            devHandoff = null;
            devA2dp = null;
            devHeadset = null;
            devRoute = null;
            devSetupTitle = devSetupHint = null;
            devDelayBox = null;
            devCapability = null;
            devBridge = null;
            devMedia = null;
            devAutoStart = null;
            devBridgeCard = null;
            devBleSwitch = null;
            devTakeRow = devYieldRow = null;
            syncOnlySwitch = null;
            devFallbackTitle = null;
            devFallbackSwitch = null;
            devIdleSlider = null;
            devIdleValue = null;
            devIdleHint = null;
        }
    }

    private View buildOverlayPage(String id, ScrollView[] scrollOut) {
        LinearLayout pageRoot = column();
        pageRoot.setClickable(true);

        String pageTitle = EARBUD.equals(id) ? "耳机设置"
                : GUIDE.equals(id) ? "使用指南"
                : SETTINGS.equals(id) ? "设置" : "开发者选项";

        LinearLayout bar = horizontal();
        bar.setPadding(dp(6), 0, dp(12), 0);
        bar.addView(iconButton(HaloIcons.Kind.BACK, "返回", () -> popTopPage(true)),
                new LinearLayout.LayoutParams(dp(48), dp(48)));
        TextView titleView = text(pageTitle, 22, t.ink, 720);
        titleView.setAccessibilityHeading(true);
        titleView.setPadding(dp(4), 0, 0, 0);
        bar.addView(titleView, weight());
        pageRoot.addView(bar, new LinearLayout.LayoutParams(-1, dp(64)));

        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        scrollOut[0] = scroll;

        LinearLayout content = column();
        int pad = dp(20);
        content.setPadding(pad, dp(4), pad, dp(48));

        if (EARBUD.equals(id)) {
            buildEarbudPageBody(content);
        } else if (GUIDE.equals(id)) {
            buildGuidePageBody(content);
        } else if (SETTINGS.equals(id)) {
            buildSettingsPageBody(content);
        } else {
            buildDeveloperPageBody(content);
        }

        scroll.addView(content, new ScrollView.LayoutParams(-1, -2));
        pageRoot.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        return pageRoot;
    }

    // ---- Earbud Settings (Consumer)

    private void buildEarbudPageBody(LinearLayout body) {
        addGroupTitle(body, "聆听");
        LinearLayout listening = createCard();

        earbudOneBudRow = listRow(listening);
        TextView[] oneTexts = titled(earbudOneBudRow, "单耳降噪", "只戴一只耳机时也开启降噪", t.ink);
        earbudOneBudSub = oneTexts[1];
        earbudOneBudSwitch = new PodControls.GlassSwitch(activity, t.dark, "单耳降噪",
                v -> submitEarbudSetting(EarbudCommands.ONE_BUD_ANC, EarbudCommands.booleanValue(v == 1)));
        earbudOneBudRow.addView(earbudOneBudSwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));

        earbudSwipeRow = listRow(listening);
        TextView[] swipeTexts = titled(earbudSwipeRow, "滑动调节音量", "上下轻滑耳机柄调节音量", t.ink);
        earbudSwipeSub = swipeTexts[1];
        earbudSwipeSwitch = new PodControls.GlassSwitch(activity, t.dark, "滑动调节音量",
                v -> submitEarbudSetting(EarbudCommands.VOLUME_SWIPE, EarbudCommands.booleanValue(v == 1)));
        earbudSwipeRow.addView(earbudSwipeSwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));
        body.addView(listening, cardMargin());

        addGroupTitle(body, "佩戴");
        LinearLayout wear = createCard();
        LinearLayout pauseRow = listRow(wear);
        titled(pauseRow, "摘下自动暂停", "摘下耳机自动暂停，1 分钟内戴回继续播放", t.ink);
        earbudAutoPauseSwitch = new PodControls.GlassSwitch(activity, t.dark, "摘下自动暂停", v -> {
            HandoffService.setEarAutoPause(activity, target, v == 1);
            bindEarAutoPause();
        });
        pauseRow.addView(earbudAutoPauseSwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));
        body.addView(wear, cardMargin());

        addGroupTitle(body, "本机音量");
        LinearLayout volCard = createCard();
        volCard.setPadding(dp(20), dp(16), dp(20), dp(16));
        LinearLayout volHead = horizontal();
        ImageView volIc = iconView(HaloIcons.Kind.VOL, t.muted, 20);
        LinearLayout.LayoutParams vip = new LinearLayout.LayoutParams(dp(20), dp(20));
        vip.rightMargin = dp(10);
        volHead.addView(volIc, vip);
        volHead.addView(text("媒体音量", 16, t.ink, 500), weight());
        localVolumeValue = text("--", 15, t.accent, 650);
        volHead.addView(localVolumeValue);
        volCard.addView(volHead, new LinearLayout.LayoutParams(-1, -2));

        localVolumeSlider = new PodControls.VolumeSlider(activity, t.dark, value -> {
            if (audio == null) return;
            try {
                audio.setStreamVolume(AudioManager.STREAM_MUSIC, value, 0);
                updateLocalVolume();
            } catch (SecurityException e) {
                showNotice("系统未允许调节媒体音量");
            }
        });
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, dp(48));
        slp.topMargin = dp(6);
        volCard.addView(localVolumeSlider, slp);
        volCard.addView(text("调节这台设备的媒体音量", 12, t.muted, 400));
        body.addView(volCard, cardMargin());

        addFooterHint(body, "不同型号 AirPods 支持的选项会自动适配。");
    }

    // ---- Settings (Consumer + single Developer entry)

    private void buildSettingsPageBody(LinearLayout body) {
        addGroupTitle(body, "我的耳机");
        LinearLayout devCard = createCard();

        LinearLayout currentRow = listRow(devCard);
        addLeadIcon(currentRow, HaloIcons.Kind.BUDS, t.muted, t.surfaceSubtle);
        TextView[] curTexts = titled(currentRow, actions.deviceName(), "点击更换已配对耳机", t.ink);
        settingsDeviceName = curTexts[0];
        settingsDeviceSub = curTexts[1];
        TextView changeChip = chip("更换");
        styleChip(changeChip, 3, "更换");
        currentRow.addView(changeChip);
        t.makeClickable(currentRow, Color.TRANSPARENT, 0, this::openDevicePicker);

        LinearLayout btRow = listRow(devCard);
        addLeadIcon(btRow, HaloIcons.Kind.BT, t.muted, t.surfaceSubtle);
        titled(btRow, "系统蓝牙设置", "配对、重命名或移除耳机", t.ink);
        btRow.addView(iconView(HaloIcons.Kind.CHEVRON, t.ink3, 18), new LinearLayout.LayoutParams(dp(18), dp(18)));
        t.makeClickable(btRow, Color.TRANSPARENT, 0, actions::openBluetooth);
        body.addView(devCard, cardMargin());

        addGroupTitle(body, "权限");
        settingsPermsCard = createCard();
        body.addView(settingsPermsCard, cardMargin());

        addGroupTitle(body, "帮助与关于");
        LinearLayout aboutCard = createCard();
        LinearLayout guideEntry = listRow(aboutCard);
        addLeadIcon(guideEntry, HaloIcons.Kind.BOOK, t.accent, t.accentTint);
        titled(guideEntry, "使用指南", "首次连接教程 · 三星 OHO+ 侧滑手势", t.ink);
        guideEntry.addView(iconView(HaloIcons.Kind.CHEVRON, t.ink3, 18), new LinearLayout.LayoutParams(dp(18), dp(18)));
        t.makeClickable(guideEntry, Color.TRANSPARENT, 0, () -> showGuide(0));

        LinearLayout verRow = listRow(aboutCard);
        titled(verRow, "LinkPods", "版本 " + appVersionName(), t.ink);

        LinearLayout devEntry = listRow(aboutCard);
        addLeadIcon(devEntry, HaloIcons.Kind.CODE, t.muted, t.surfaceSubtle);
        titled(devEntry, "开发者选项", "按 Root 情况查看建议、实验功能与连接诊断", t.ink);
        devEntry.addView(iconView(HaloIcons.Kind.CHEVRON, t.ink3, 18), new LinearLayout.LayoutParams(dp(18), dp(18)));
        t.makeClickable(devEntry, Color.TRANSPARENT, 0, () -> show(DEVELOPER));
        body.addView(aboutCard, cardMargin());
    }

    // ---- Guide (First-time setup + Samsung One Hand Operation+ tutorial)

    private void buildGuidePageBody(LinearLayout body) {
        LinearLayout switcher = horizontal();
        switcher.setBackground(t.rounded(t.surfaceSubtle, UiTheme.PILL_RADIUS_DP));
        switcher.setPadding(dp(4), dp(4), dp(4), dp(4));

        guideTabSetup = text("首次连接", 14, t.ink, 620);
        guideTabSetup.setGravity(Gravity.CENTER);
        t.makeClickable(guideTabSetup, Color.TRANSPARENT, UiTheme.PILL_RADIUS_DP, () -> {
            guideTab = 0;
            renderGuideTab();
        });
        switcher.addView(guideTabSetup, new LinearLayout.LayoutParams(0, dp(40), 1f));

        guideTabOho = text("三星 OHO+ 手势", 14, t.muted, 620);
        guideTabOho.setGravity(Gravity.CENTER);
        t.makeClickable(guideTabOho, Color.TRANSPARENT, UiTheme.PILL_RADIUS_DP, () -> {
            guideTab = 1;
            renderGuideTab();
        });
        switcher.addView(guideTabOho, new LinearLayout.LayoutParams(0, dp(40), 1f));

        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, -2);
        sp.bottomMargin = dp(16);
        body.addView(switcher, sp);

        guideBodyHost = column();
        body.addView(guideBodyHost, new LinearLayout.LayoutParams(-1, -2));
        renderGuideTab();
    }

    private void renderGuideTab() {
        if (guideBodyHost == null || guideTabSetup == null || guideTabOho == null) return;
        boolean isOho = guideTab == 1;
        guideTabSetup.setBackground(isOho ? null : t.rounded(t.surface, UiTheme.PILL_RADIUS_DP));
        guideTabSetup.setTextColor(isOho ? t.muted : t.ink);
        guideTabOho.setBackground(isOho ? t.rounded(t.surface, UiTheme.PILL_RADIUS_DP) : null);
        guideTabOho.setTextColor(isOho ? t.ink : t.muted);

        guideBodyHost.removeAllViews();
        if (isOho) {
            renderOhoGuide(guideBodyHost);
        } else {
            renderFirstConnectGuide(guideBodyHost);
        }
        if (ValueAnimator.areAnimatorsEnabled()) {
            guideBodyHost.setAlpha(0f);
            guideBodyHost.setTranslationY(dp(8));
            guideBodyHost.animate().alpha(1f).translationY(0f)
                    .setDuration(UiTheme.DUR_BASE).setInterpolator(UiTheme.EASE_DECEL).start();
        }
    }

    private void renderFirstConnectGuide(LinearLayout host) {
        LinearLayout intro = createCard();
        intro.setBackground(t.rounded(t.accentTint, UiTheme.TILE_RADIUS_DP));
        intro.setPadding(dp(18), dp(14), dp(18), dp(14));
        TextView introText = text("按下面 4 步完成首次连接，日常听歌与设备切换即可上手。", 13.5f, t.ink, 500);
        introText.setLineSpacing(t.dpf(3), 1f);
        intro.addView(introText);
        host.addView(intro, cardMargin());

        LinearLayout steps = createCard();
        addGuideStep(steps, 1,
                "先在系统蓝牙配对 AirPods",
                "打开耳机盒盖，长按盒背按钮直到白灯闪烁，在系统蓝牙中完成配对，并先播放一段音频确认耳机正常出声。",
                "打开系统蓝牙", actions::openBluetooth);

        boolean btOk = btFlag != null ? btFlag : (audioSnapshot != null && audioSnapshot.permissionGranted);
        addGuideStep(steps, 2,
                "允许“附近设备”并选择你的耳机",
                "回到 LinkPods 授予附近设备权限，选择刚才配对好的 AirPods，点击首页「连接耳机」即可开始使用。",
                btOk ? "选择耳机" : "允许附近设备",
                btOk ? this::openDevicePicker : actions::requestNearby);

        addGuideStep(steps, 3,
                "开启“自动切换设备”（可选）",
                "想在平板/手机与 iPhone 之间随播放自动切换耳机，打开首页「自动切换设备」并允许「通知使用权」，让应用感知何时开始或暂停播放。",
                "打开通知使用权", actions::openMediaAccess);

        addGuideStep(steps, 4,
                "如果看不到降噪或电量怎么办？",
                "不同 Android 系统的蓝牙限制不同。若系统蓝牙能正常听歌但暂时无法切换降噪，日常播放不受影响；需要排查或查看兼容方案时，可在「设置 → 开发者选项」中查看。",
                null, null);
        host.addView(steps, cardMargin());

        TextView toOho = text("三星手机 / 平板用户？看看 OHO+ 侧滑手势教程 ›", 13.5f, t.accent, 600);
        toOho.setGravity(Gravity.CENTER);
        toOho.setPadding(dp(12), dp(12), dp(12), dp(12));
        t.makeClickable(toOho, Color.TRANSPARENT, UiTheme.PILL_RADIUS_DP, () -> {
            guideTab = 1;
            renderGuideTab();
        });
        host.addView(toOho, new LinearLayout.LayoutParams(-1, -2));
    }

    private void renderOhoGuide(LinearLayout host) {
        LinearLayout visualCard = createCard();
        visualCard.setPadding(dp(16), dp(16), dp(16), dp(14));
        HaloViews.OhoGestureDiagramView diagram = new HaloViews.OhoGestureDiagramView(activity, t);
        visualCard.addView(diagram, new LinearLayout.LayoutParams(-1, dp(158)));
        TextView cap = text("配合三星 One Hand Operation+，看剧或玩游戏时从屏幕边缘一滑即可切换降噪或弹出迷你控制卡片，不离开当前画面。", 12.5f, t.muted, 400);
        cap.setLineSpacing(t.dpf(3), 1f);
        cap.setPadding(dp(4), dp(8), dp(4), 0);
        visualCard.addView(cap);
        host.addView(visualCard, cardMargin());

        addGroupTitle(host, "方式一 · 边缘一滑直接触发（推荐）");
        LinearLayout method1 = createCard();
        addGuideStep(method1, 1,
                "打开 One Hand Operation+",
                "在三星手机或平板上打开「One Hand Operation+」（如未安装，可在三星应用商店或 Good Lock 中免费下载）。",
                null, null);
        addGuideStep(method1, 2,
                "选一个顺手的滑动方向",
                "点开「左侧手柄」或「右侧手柄」，选择一个常用方向（推荐「斜向上滑」或「长滑」，避免和返回手势冲突）。",
                null, null);
        addGuideStep(method1, 3,
                "绑定「LinkPods 快捷操作」",
                "动作类型选择「快捷方式」，在列表里找到「LinkPods 快捷操作」，再挑选一个你想触发的动作即可，触发时不会跳出当前应用。",
                null, null);
        addDivider(method1);
        LinearLayout pillsBox = column();
        pillsBox.setPadding(dp(20), dp(12), dp(20), dp(16));
        pillsBox.addView(text("支持绑定的 8 个快捷动作", 12, t.muted, 600));
        addTagRow(pillsBox, new String[]{"切换降噪模式", "降噪模式", "通透模式", "自适应模式"});
        addTagRow(pillsBox, new String[]{"关闭降噪", "切到本机", "让出音频", "保持在本机"});
        method1.addView(pillsBox, new LinearLayout.LayoutParams(-1, -2));
        host.addView(method1, cardMargin());

        addGroupTitle(host, "方式二 · 边缘一滑弹出迷你控制卡");
        LinearLayout method2 = createCard();
        addGuideStep(method2, 1,
                "动作选择「弹出小组件」",
                "在 One Hand Operation+ 中选择一个滑动方向，动作类型选择「弹出小组件（Widget pop-up）」。",
                null, null);
        addGuideStep(method2, 2,
                "选中「LinkPods 快捷控制」",
                "在系统小组件列表里找到「LinkPods 快捷控制」卡片并确认。",
                null, null);
        addGuideStep(method2, 3,
                "全屏随时呼出，用完即收",
                "之后在任何应用里从边缘一滑就会浮出迷你控制卡片：可看电量、一键切通透/降噪、切到本机或锁定本机，点空白处自动收起。",
                null, null);
        host.addView(method2, cardMargin());

        TextView launchOho = text("打开 One Hand Operation+", 15, t.accentInk, 650);
        launchOho.setGravity(Gravity.CENTER);
        t.makeClickable(launchOho, t.accent, UiTheme.PILL_RADIUS_DP, this::tryOpenOhoApp);
        UiTheme.attachPressScale(launchOho, 0.97f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, dp(50));
        lp.topMargin = dp(4);
        host.addView(launchOho, lp);

        addFooterHint(host, "小贴士：也可以长按桌面空白处添加「LinkPods 快捷控制」桌面小组件，或长按桌面 LinkPods 图标把常用模式拖到主屏。");
    }

    private void addGuideStep(LinearLayout card, int number, String title, String desc,
                              String actionLabel, Runnable action) {
        addDivider(card);
        LinearLayout row = horizontal();
        row.setGravity(Gravity.TOP);
        row.setPadding(dp(18), dp(16), dp(18), dp(16));

        TextView badgeNum = text(String.valueOf(number), 13, t.accent, 700);
        badgeNum.setGravity(Gravity.CENTER);
        badgeNum.setBackground(t.oval(t.accentTint));
        LinearLayout.LayoutParams np = new LinearLayout.LayoutParams(dp(28), dp(28));
        np.rightMargin = dp(14);
        np.topMargin = dp(1);
        row.addView(badgeNum, np);

        LinearLayout content = column();
        content.addView(text(title, 15.5f, t.ink, 620));
        TextView d = text(desc, 13, t.muted, 400);
        d.setLineSpacing(t.dpf(3.5f), 1f);
        d.setPadding(0, dp(4), 0, 0);
        content.addView(d);

        if (actionLabel != null && action != null) {
            TextView btn = text(actionLabel, 13, t.accent, 620);
            btn.setGravity(Gravity.CENTER);
            btn.setPadding(dp(14), dp(8), dp(14), dp(8));
            t.makeClickable(btn, t.accentTint, UiTheme.PILL_RADIUS_DP, action);
            UiTheme.attachPressScale(btn, 0.97f);
            LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-2, -2);
            bp.topMargin = dp(10);
            content.addView(btn, bp);
        }
        row.addView(content, weight());
        card.addView(row, new LinearLayout.LayoutParams(-1, -2));
    }

    private void addTagRow(LinearLayout parent, String[] labels) {
        LinearLayout row = horizontal();
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, -2);
        rp.topMargin = dp(8);
        for (int i = 0; i < labels.length; i++) {
            TextView tag = text(labels[i], 11.5f, t.ink, 500);
            tag.setGravity(Gravity.CENTER);
            tag.setMaxLines(1);
            tag.setEllipsize(TextUtils.TruncateAt.END);
            tag.setPadding(dp(6), dp(6), dp(6), dp(6));
            tag.setBackground(t.rounded(t.surfaceSubtle, 12));
            LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(0, -2, 1f);
            if (i > 0) tp.leftMargin = dp(6);
            row.addView(tag, tp);
        }
        parent.addView(row, rp);
    }

    private void tryOpenOhoApp() {
        try {
            android.content.Intent intent = activity.getPackageManager()
                    .getLaunchIntentForPackage("com.samsung.android.sidegesturepad");
            if (intent != null) {
                activity.startActivity(intent);
                return;
            }
            android.content.Intent goodLock = activity.getPackageManager()
                    .getLaunchIntentForPackage("com.samsung.android.goodlock");
            if (goodLock != null) {
                activity.startActivity(goodLock);
                return;
            }
        } catch (Exception ignored) {}
        showNotice("未检测到 One Hand Operation+，请在三星应用商店搜索安装");
    }

    // ---- Developer Options (All diagnostics, Root/bridge, experiments, session ops, logs)

    private boolean directOnlyBuild() {
        int id = activity.getResources().getIdentifier("linkpods_direct_only", "bool", activity.getPackageName());
        return id != 0 && activity.getResources().getBoolean(id);
    }

    private void buildDeveloperPageBody(LinearLayout body) {
        boolean directOnly = directOnlyBuild();
        LinearLayout overview = createCard();
        overview.setBackground(t.rounded(t.accentTint, 22));
        TextView[] advice = titled(listRow(overview), "当前建议", "正在读取连接状态", t.accent);
        devSetupTitle = advice[0];
        devSetupHint = advice[1];
        devSetupHint.setTextColor(t.ink);
        body.addView(overview, cardMargin());

        addGroupTitle(body, directOnly ? "3D 直连版 · 如何设置" : "我的设备该开哪些？");
        LinearLayout guide = createCard();
        titled(listRow(guide), "已有 Root", directOnly
                ? "此包不使用 Root。直连成功后按需启用自动交接，免 Root 交接保持关闭。"
                : "先直连。直连或桥接已就绪时，按需启用自动交接，免 Root 交接保持关闭。", t.ink);
        boolean supportsFallback = CompanionLink.profileOnly() || Build.VERSION.SDK_INT >= 37;
        titled(listRow(guide), "没有 Root", supportsFallback
                ? "直连成功就用普通自动交接。控制通道一直连不上，才考虑免 Root 交接实验。"
                : "直连成功就可用普通自动交接。本机不提供免 Root 交接实验，缺电量时可试前台 BLE 估算。", t.ink);
        titled(listRow(guide), "支持临时 Root", directOnly
                ? "此包仅支持直连，不含临时 Root 或兼容桥接。请按没有 Root 的建议设置。"
                : "先直连。仅在提示协议不支持时考虑桥接，需安装包、固件和蓝牙模块匹配。桥接成功后按已有 Root 的建议设置。", t.ink);
        body.addView(guide, cardMargin());

        addGroupTitle(body, "耳机控制与自动交接");
        LinearLayout opsCard = createCard();
        devActionRow(opsCard, "连接耳机（仅控制）", "只查看电量、调节降噪，不监听播放", t.accent, actions::connectEarbuds);
        devActionRow(opsCard, "启用自动交接", "与首页「自动切换设备」相同，需要通知使用权", t.accent, actions::enableHandoff);
        devActionRow(opsCard, "关闭自动交接（保留控制）", "停止监听播放，保留电量和降噪控制", t.accent, actions::disableHandoff);
        devTakeRow = devActionRow(opsCard, "手动切换到此耳机", null, t.accent, actions::manualHandoff);
        devYieldRow = devActionRow(opsCard, "立即让出耳机", null, t.accent, actions::manualYield);
        devActionRow(opsCard, "刷新设备与耳机状态", "重新拉取已配对设备与设置回报", t.accent, actions::refreshDevices);
        devActionRow(opsCard, "停止后台控制服务", "断开控制通道，不影响系统蓝牙音频", t.danger, actions::stopConnection);
        body.addView(opsCard, cardMargin());

        addGroupTitle(body, "兼容桥接");
        devBridgeCard = createCard();
        if (directOnly) {
            titled(listRow(devBridgeCard), "此包仅支持直连", "未包含兼容桥接。无法直连时，系统蓝牙仍可单独使用。", t.ink);
        } else {
            devActionRow(devBridgeCard, "检查 Root 与运行环境", "仅用于排查兼容性，不会开启自动交接", t.accent, actions::checkEnvironment);
            devActionRow(devBridgeCard, "准备兼容桥接", "仅在明确缺少系统兼容能力时需要；临时 Root 需单独确认", t.accent, actions::prepareBridge);
            addDivider(devBridgeCard);
            detach(environmentStatus);
            environmentStatus.setBackground(t.rounded(t.surfaceSubtle, UiTheme.INNER_RADIUS_DP));
            environmentStatus.setPadding(dp(14), dp(12), dp(14), dp(12));
            LinearLayout.LayoutParams ep = new LinearLayout.LayoutParams(-1, -2);
            ep.setMargins(dp(14), dp(12), dp(14), dp(14));
            devBridgeCard.addView(environmentStatus, ep);
        }
        body.addView(devBridgeCard, cardMargin());
        if (!directOnly) addFooterHint(body, "桥接仅使用精确匹配的兼容适配；临时 Root 需要单独确认，且会在应用数据目录写入运行文件。");

        addGroupTitle(body, "实验功能");
        addFooterHint(body, supportsFallback
                ? "默认全部关闭。仅同步和免 Root 交接都需要先启用自动交接，两者不能同时生效。"
                : "默认全部关闭。仅同步播放状态需要先启用自动交接。");
        LinearLayout expCard = createCard();
        LinearLayout syncRow = listRow(expCard);
        titled(syncRow, "仅同步播放状态", "不希望抢占、暂停或断连时可试用。仅报告播放状态，无法保证自动切换", t.ink);
        syncOnlySwitch = new PodControls.GlassSwitch(activity, t.dark, "仅同步播放状态", v -> {
            HandoffService.setSyncOnly(activity, target, v == 1);
            bindFallback();
            bindEarAutoPause();
            renderAudioBridge();
        });
        syncRow.addView(syncOnlySwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));
        LinearLayout bleRow = listRow(expCard);
        titled(bleRow, "前台 BLE 广播电量（估算）", "缺少电量时可选。仅在前台估算电量，不影响控制或交接", t.ink);
        devBleSwitch = new PodControls.GlassSwitch(activity, t.dark, "前台 BLE 广播电量", v -> {
            actions.setBleBatteryEnabled(v == 1);
            if (devBleSwitch != null) devBleSwitch.bind(actions.isBleBatteryEnabled(), true);
        });
        bleRow.addView(devBleSwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));

        if (supportsFallback) {
            LinearLayout fbRow = listRow(expCard);
            String fbDesc = CompanionLink.profileOnly()
                    ? "控制通道未就绪时，播放尝试连接，暂停后可能断开媒体和通话音频"
                    : "需系统关联。控制通道不可用时，播放可连接耳机，暂停后自动断开蓝牙音频";
            devFallbackTitle = titled(fbRow, "免 Root 交接实验", fbDesc, t.ink)[0];
            devFallbackSwitch = new PodControls.GlassSwitch(activity, t.dark, "免 Root 交接实验", v -> {
                CompanionLink.toggle(activity, target);
                bindFallback();
            });
            fbRow.addView(devFallbackSwitch, new LinearLayout.LayoutParams(dp(58), dp(48)));

            addDivider(expCard);
            LinearLayout delayBox = column();
            delayBox.setPadding(dp(20), dp(12), dp(20), dp(14));
            LinearLayout dHead = horizontal();
            dHead.addView(text("空闲自动让出延迟", 15, t.ink, 500), weight());
            devIdleValue = text(CompanionLink.DEFAULT_IDLE_RELEASE_SEC + " 秒", 14, t.accent, 650);
            dHead.addView(devIdleValue);
            delayBox.addView(dHead, new LinearLayout.LayoutParams(-1, -2));

            LinearLayout sRow = horizontal();
            TextView minL = text(CompanionLink.MIN_IDLE_RELEASE_SEC + "s", 12, t.muted, 400);
            minL.setGravity(Gravity.CENTER);
            sRow.addView(minL, new LinearLayout.LayoutParams(dp(26), dp(48)));
            devIdleSlider = new PodControls.VolumeSlider(activity, t.dark, v -> {
                CompanionLink.setIdleReleaseSeconds(activity, v + CompanionLink.MIN_IDLE_RELEASE_SEC);
                bindFallback();
            });
            sRow.addView(devIdleSlider, new LinearLayout.LayoutParams(0, dp(48), 1f));
            TextView maxL = text(CompanionLink.MAX_IDLE_RELEASE_SEC + "s", 12, t.muted, 400);
            maxL.setGravity(Gravity.CENTER);
            sRow.addView(maxL, new LinearLayout.LayoutParams(dp(30), dp(48)));
            delayBox.addView(sRow, new LinearLayout.LayoutParams(-1, -2));

            devIdleHint = text("", 12, t.muted, 400);
            devIdleHint.setPadding(dp(2), dp(2), 0, 0);
            delayBox.addView(devIdleHint);
            devDelayBox = delayBox;
            expCard.addView(delayBox, new LinearLayout.LayoutParams(-1, -2));
        }
        body.addView(expCard, cardMargin());
        bindFallback();

        addGroupTitle(body, "连接详情");
        LinearLayout diagCard = createCard();
        diagCard.setPadding(0, dp(4), 0, dp(4));
        devModelInfo = keyValueRow(diagCard, "型号与固件");
        devAacp = keyValueRow(diagCard, "耳机控制 (AACP)");
        devHandoff = keyValueRow(diagCard, "自动交接");
        devA2dp = keyValueRow(diagCard, "媒体音频 (A2DP)");
        devHeadset = keyValueRow(diagCard, "通话音频 (HFP)");
        devRoute = keyValueRow(diagCard, "系统路由");
        devCapability = keyValueRow(diagCard, "连接能力");
        devBridge = keyValueRow(diagCard, "兼容桥接");
        devMedia = keyValueRow(diagCard, "媒体状态权限");
        devAutoStart = keyValueRow(diagCard, "蓝牙自动启停");
        body.addView(diagCard, cardMargin());

        LinearLayout logHead = horizontal();
        logHead.setPadding(dp(16), dp(16), dp(8), dp(8));
        logHead.addView(text("运行记录", 13, t.muted, 600), weight());
        TextView copyChip = chip("复制");
        styleChip(copyChip, 3, "复制");
        t.makeClickable(copyChip, t.accentTint, UiTheme.PILL_RADIUS_DP, this::copyLogs);
        logHead.addView(copyChip);
        body.addView(logHead, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout logCard = createCard();
        detach(logOutput);
        logOutput.setBackground(t.rounded(t.surfaceSubtle, UiTheme.INNER_RADIUS_DP));
        logOutput.setPadding(dp(14), dp(12), dp(14), dp(12));
        logOutput.setMinHeight(dp(88));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(dp(12), dp(12), dp(12), dp(12));
        logCard.addView(logOutput, lp);
        body.addView(logCard, cardMargin());

        TextView buildInfo = text(developerBuildLabel(), 12, t.muted, 500);
        buildInfo.setGravity(Gravity.CENTER);
        buildInfo.setPadding(0, dp(10), 0, dp(4));
        body.addView(buildInfo, new LinearLayout.LayoutParams(-1, -2));
    }

    private void copyLogs() {
        CharSequence content = logOutput.getText();
        if (content == null || content.length() == 0) {
            showNotice("当前暂无运行记录");
            return;
        }
        ClipboardManager cm = activity.getSystemService(ClipboardManager.class);
        if (cm != null) {
            cm.setPrimaryClip(ClipData.newPlainText("LinkPods Logs", content));
            showNotice("已复制运行记录");
        }
    }

    // ---------------------------------------------------------------- BOTTOM SHEETS

    private void openSheet(String kind) {
        currentSheet = kind;
        sheetHost.removeAllViews();

        LinearLayout card = column();
        card.setClickable(true);
        card.setPadding(dp(20), dp(10), dp(20), dp(28));
        FrameLayout.LayoutParams lp;
        if (tablet) {
            card.setBackground(t.rounded(t.surface, UiTheme.SHEET_RADIUS_DP));
            lp = new FrameLayout.LayoutParams(dp(560), -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            lp.bottomMargin = dp(24);
        } else {
            card.setBackground(t.roundedTop(t.surface, UiTheme.SHEET_RADIUS_DP));
            lp = new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM);
        }

        View grab = new View(activity);
        grab.setBackground(t.rounded(UiTheme.withAlpha(t.ink3, 130), UiTheme.PILL_RADIUS_DP));
        LinearLayout.LayoutParams gp = new LinearLayout.LayoutParams(dp(36), dp(4));
        gp.gravity = Gravity.CENTER_HORIZONTAL;
        gp.bottomMargin = dp(14);
        card.addView(grab, gp);

        if ("status".equals(kind)) {
            buildStatusSheetContent(card);
        } else {
            buildPickerSheetContent(card);
        }

        sheetHost.addView(card, lp);
        sheetHost.setVisibility(View.VISIBLE);
        sheetScrim.setVisibility(View.VISIBLE);

        if (ValueAnimator.areAnimatorsEnabled()) {
            sheetScrim.setAlpha(0f);
            sheetScrim.animate().alpha(1f).setDuration(260).start();
            card.setTranslationY(dp(320));
            card.animate().translationY(0f)
                    .setDuration(UiTheme.DUR_EMPH)
                    .setInterpolator(UiTheme.EASE_DECEL)
                    .start();
        } else {
            sheetScrim.setAlpha(1f);
            card.setTranslationY(0f);
        }
    }

    private void buildStatusSheetContent(LinearLayout card) {
        String title = consumerHeadline(currentSummary);
        String detail = consumerDetail(currentSummary);

        TextView h = text(title, 20, t.ink, 700);
        h.setPadding(dp(4), dp(4), dp(4), dp(8));
        card.addView(h);

        TextView p = text(detail, 14, t.muted, 400);
        p.setLineSpacing(t.dpf(4), 1f);
        p.setPadding(dp(4), 0, dp(4), dp(18));
        card.addView(p);

        boolean hasAction = currentSummary != null && currentSummary.hasPrimaryAction()
                && currentSummary.primaryAction != StatusSummary.PrimaryAction.OPEN_APP;
        if (hasAction) {
            TextView cta = text(heroActionLabel(currentSummary.primaryAction), 16, t.accentInk, 650);
            cta.setGravity(Gravity.CENTER);
            t.makeClickable(cta, t.accent, UiTheme.PILL_RADIUS_DP, () -> {
                closeSheet();
                runHeroAction();
            });
            UiTheme.attachPressScale(cta, 0.97f);
            card.addView(cta, new LinearLayout.LayoutParams(-1, dp(52)));
        } else {
            TextView okBtn = text("好的", 15, t.ink, 620);
            okBtn.setGravity(Gravity.CENTER);
            t.makeClickable(okBtn, t.surfaceSubtle, UiTheme.PILL_RADIUS_DP, this::closeSheet);
            card.addView(okBtn, new LinearLayout.LayoutParams(-1, dp(48)));
        }
    }

    private void buildPickerSheetContent(LinearLayout card) {
        TextView h = text("选择你的 AirPods", 20, t.ink, 700);
        h.setPadding(dp(4), dp(4), dp(4), dp(6));
        card.addView(h);

        TextView p = text("仅列出系统蓝牙中已配对的设备。", 14, t.muted, 400);
        p.setPadding(dp(4), 0, dp(4), dp(14));
        card.addView(p);

        List<DeviceOption> options = actions.bondedDevices();
        int selectedIdx = actions.selectedDeviceIndex();
        if (options.isEmpty()) {
            TextView empty = text("暂未发现已配对耳机，请先在系统蓝牙中配对 AirPods。", 14, t.muted, 400);
            empty.setPadding(dp(8), dp(12), dp(8), dp(16));
            card.addView(empty);
        } else {
            ScrollView listScroll = new ScrollView(activity);
            listScroll.setVerticalScrollBarEnabled(false);
            LinearLayout list = column();
            for (int i = 0; i < options.size(); i++) {
                final int index = i;
                DeviceOption opt = options.get(i);
                boolean sel = i == selectedIdx;
                LinearLayout row = horizontal();
                row.setPadding(dp(14), dp(12), dp(14), dp(12));
                row.setMinimumHeight(dp(58));
                t.makeClickable(row, sel ? t.accentTint : Color.TRANSPARENT, 20, () -> {
                    actions.selectDevice(index);
                    closeSheet();
                    showNotice("已选择 " + opt.name);
                });

                View radio = buildRadioDot(sel);
                LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(dp(22), dp(22));
                rp.rightMargin = dp(12);
                row.addView(radio, rp);

                addLeadIcon(row, HaloIcons.Kind.BUDS, sel ? t.accent : t.muted, sel ? t.surface : t.surfaceSubtle);
                String sub = opt.subtitle.isEmpty() ? (opt.isAirPods ? "AirPods · 已配对" : "已配对蓝牙设备") : opt.subtitle;
                titled(row, opt.name, sub, t.ink);

                LinearLayout.LayoutParams itemLp = new LinearLayout.LayoutParams(-1, -2);
                itemLp.bottomMargin = dp(4);
                list.addView(row, itemLp);
            }
            listScroll.addView(list, new ScrollView.LayoutParams(-1, -2));
            int maxListH = dp(Math.min(260, options.size() * 64 + 8));
            card.addView(listScroll, new LinearLayout.LayoutParams(-1, maxListH));
        }

        LinearLayout btBtn = horizontal();
        btBtn.setGravity(Gravity.CENTER);
        ImageView btIc = iconView(HaloIcons.Kind.BT, t.ink, 18);
        LinearLayout.LayoutParams bip = new LinearLayout.LayoutParams(dp(18), dp(18));
        bip.rightMargin = dp(6);
        btBtn.addView(btIc, bip);
        btBtn.addView(text("去系统蓝牙配对新耳机", 15, t.ink, 620));
        t.makeClickable(btBtn, t.surfaceSubtle, UiTheme.PILL_RADIUS_DP, () -> {
            closeSheet();
            actions.openBluetooth();
        });
        LinearLayout.LayoutParams btp = new LinearLayout.LayoutParams(-1, dp(48));
        btp.topMargin = dp(14);
        card.addView(btBtn, btp);
    }

    private View buildRadioDot(boolean selected) {
        FrameLayout outer = new FrameLayout(activity);
        outer.setBackground(t.outlined(Color.TRANSPARENT, selected ? t.accent : t.ink3, 2f, UiTheme.PILL_RADIUS_DP));
        if (selected) {
            View inner = new View(activity);
            inner.setBackground(t.oval(t.accent));
            outer.addView(inner, new FrameLayout.LayoutParams(dp(10), dp(10), Gravity.CENTER));
        }
        return outer;
    }

    private void closeSheet() {
        if (currentSheet.isEmpty()) return;
        currentSheet = "";
        if (!ValueAnimator.areAnimatorsEnabled() || sheetHost.getChildCount() == 0) {
            sheetHost.removeAllViews();
            sheetHost.setVisibility(View.GONE);
            sheetScrim.setAlpha(0f);
            sheetScrim.setVisibility(View.GONE);
            return;
        }
        View card = sheetHost.getChildAt(0);
        sheetScrim.animate().alpha(0f).setDuration(UiTheme.DUR_EXIT)
                .withEndAction(() -> sheetScrim.setVisibility(View.GONE)).start();
        card.animate().translationY(dp(320))
                .setDuration(UiTheme.DUR_EXIT)
                .setInterpolator(UiTheme.EASE_ACCEL)
                .withEndAction(() -> {
                    sheetHost.removeAllViews();
                    sheetHost.setVisibility(View.GONE);
                }).start();
    }

    // ---------------------------------------------------------------- DATA BINDING

    void bindSummary(StatusSummary summary) {
        currentSummary = summary;
        renderHeroMode();
    }

    void bindRuntimeFlags(boolean btGranted, boolean mediaAccessGranted, boolean notifGranted,
                          boolean autoStartOptIn, boolean autoStartSuppressed) {
        btFlag = btGranted;
        mediaFlag = mediaAccessGranted;
        notifFlag = notifGranted;
        autoStartFlag = autoStartOptIn;
        autoStartSuppressedFlag = autoStartSuppressed;
        renderHeroMode();
        renderSettingsPermissions();
        renderDeveloperFlags();
    }

    void bindAudio(SamsungAudioSnapshot state) {
        audioSnapshot = state;
        renderAudioBridge();
        if (devA2dp != null) devA2dp.setText(state != null ? SamsungAudioPolicy.formatA2dpSummary(state) : actions.connectionStatus());
        if (devHeadset != null) devHeadset.setText(SamsungAudioPolicy.formatHeadsetSummary(state));
        if (devRoute != null) {
            String route = SamsungAudioPolicy.formatRouteSummary(state);
            if (state != null && state.permissionGranted && state.targetAddress.isEmpty()) route = "尚未选择目标耳机";
            else if (state != null && !state.routeDetail.isEmpty()) route = route + "\n" + state.routeDetail;
            devRoute.setText(route);
        }
        if (btFlag == null) {
            renderSettingsPermissions();
            renderDeveloperFlags();
        }
    }

    void bindBleBattery(BleBatteryPolicy.Snapshot state) {
        bleSnapshot = state;
        if (devBleSwitch != null) devBleSwitch.bind(actions.isBleBatteryEnabled(), true);
        renderBatteries();
    }

    void bindCapabilities(ConnectionPolicy.Snapshot state, boolean mediaAllowed) {
        capabilities = state;
        mediaGranted = mediaAllowed;
        if (devCapability != null) devCapability.setText(state == null || state.description == null ? "控制会话尚未启动" : state.description);
        if (devBridge != null) devBridge.setText(EarbudUiPolicy.bridgeStatus(state));
        renderSetupAdvice();
        if (mediaFlag == null) {
            renderSettingsPermissions();
            renderDeveloperFlags();
        }
    }

    void bind(EarbudSnapshot state, String address) {
        bind(state, address, sessionStatus);
    }

    void bind(EarbudSnapshot state, String address, SessionStatus status) {
        String nextTarget = address == null ? "" : address;
        if (!target.equals(nextTarget)) {
            target = nextTarget;
            lastLeft = null;
            lastRight = null;
            lastCase = null;
            if (noiseSelector != null) noiseSelector.resetCapabilities();
        }
        if (state == null) state = EarbudSnapshot.empty(target, null);
        snapshot = state;
        sessionStatus = status;

        if (state.ready || state.leftBattery != null) lastLeft = state.leftBattery;
        if (state.ready || state.rightBattery != null) lastRight = state.rightBattery;
        if (state.ready || state.caseBattery != null) lastCase = state.caseBattery;

        renderHeroMode();
        renderBatteries();
        renderNoise(state);
        renderAudioBridge();
        renderTiles(state);
        renderEarbudSettings(state);
        renderSettingsDevice(state);
        renderDeveloperSession(state, status);
        bindKeepLocal();
        bindEarAutoPause();
        bindFallback();
        updateLocalVolume();
    }

    private void rebindAllToCurrentViews() {
        if (snapshot != null) bind(snapshot, target, sessionStatus);
        else updateLocalVolume();
        bindAudio(audioSnapshot);
        bindCapabilities(capabilities, mediaGranted);
        renderSettingsPermissions();
        renderDeveloperFlags();
        if (currentSummary != null) bindSummary(currentSummary);
    }

    private void renderHeroMode() {
        boolean btOk = btFlag != null ? btFlag : (audioSnapshot != null && audioSnapshot.permissionGranted);
        boolean setupNeeded = !btOk || target.isEmpty();

        String name = actions.deviceName();
        if (compactName != null) compactName.setText(name);
        if (heroName != null) heroName.setText(setupNeeded ? "欢迎使用 LinkPods" : name);

        boolean knownPro3 = !setupNeeded && isKnownPro3(snapshot, target);
        boolean connecting = sessionStatus != null && sessionStatus.serviceRunning && !sessionStatus.channelReady
                && (capabilities == null || !capabilities.compatibilityRequired)
                && !sessionStatus.fallbackEnabled;
        if (podModel != null) {
            podModel.setStatus(!setupNeeded && sessionStatus != null && sessionStatus.channelReady,
                    !setupNeeded && connecting);
        }
        if (pro3Artwork != null) {
            pro3Artwork.setVisibility(knownPro3 ? View.VISIBLE : View.GONE);
            boolean ready = snapshot != null && snapshot.ready;
            pro3Artwork.setAlpha(ready ? 1f : 0.88f);
        }
        if (genericArtwork != null) {
            genericArtwork.setVisibility(knownPro3 ? View.GONE : View.VISIBLE);
            boolean ready = sessionStatus != null && sessionStatus.channelReady;
            genericArtwork.setConnected(ready);
        }

        if (heroModel != null) {
            if (setupNeeded) {
                heroModel.setText("AirPods 的 Android 伴侣");
            } else if (snapshot != null && snapshot.modelKnown()) {
                heroModel.setText(snapshot.model.name);
            } else if (sessionStatus != null && sessionStatus.channelReady) {
                heroModel.setText("AirPods");
            } else {
                heroModel.setText("未连接");
            }
        }

        if (setupCard != null && liveHeroGroup != null && controlsColumn != null) {
            setupCard.setVisibility(setupNeeded ? View.VISIBLE : View.GONE);
            liveHeroGroup.setVisibility(setupNeeded ? View.GONE : View.VISIBLE);
            controlsColumn.setVisibility(setupNeeded ? View.GONE : View.VISIBLE);
            if (setupNeeded) {
                populateSetupSteps(btOk);
                if (auraView != null) auraView.bind(HaloViews.AuraView.MODE_NONE, false);
                return;
            }
        }

        // Determine aura state
        int auraMode = HaloViews.AuraView.MODE_NONE;
        if (snapshot != null && snapshot.ready) {
            Integer m = snapshot.value(EarbudCommands.LISTENING_MODE);
            if (m != null) auraMode = m;
            else auraMode = HaloViews.AuraView.MODE_OFF;
        }
        if (auraView != null) auraView.bind(auraMode, connecting);

        // Status pill & hero CTA
        if (statusText != null && currentSummary != null) {
            String pillText = consumerHeadline(currentSummary);
            boolean changed = !pillText.equals(statusText.getText().toString());
            statusText.setText(pillText);
            if (changed && ValueAnimator.areAnimatorsEnabled() && statusText.isLaidOut()) {
                statusText.setAlpha(0f);
                statusText.setTranslationY(dp(6));
                statusText.animate().alpha(1f).translationY(0f)
                        .setDuration(UiTheme.DUR_BASE).setInterpolator(UiTheme.EASE_DECEL).start();
            }

            int dotColor;
            int pillBg = tablet ? t.surfaceSubtle : t.surface;
            boolean pulse = false;
            int pulseDur = 1600;
            if (connecting) {
                dotColor = t.accent;
                pulse = true;
                pulseDur = 1000;
            } else if (currentSummary.level == StatusSummary.Level.NORMAL) {
                dotColor = t.ok;
            } else if (currentSummary.level == StatusSummary.Level.ATTENTION) {
                dotColor = t.warn;
                pillBg = t.warnTint;
                pulse = true;
            } else if (currentSummary.primaryAction == StatusSummary.PrimaryAction.START_CONTROL) {
                dotColor = t.ink3;
            } else {
                dotColor = t.danger;
                pillBg = t.dangerTint;
            }
            statusDot.setBackground(t.oval(dotColor));
            t.makeClickable(statusPill, pillBg, UiTheme.PILL_RADIUS_DP, () -> openSheet("status"));
            syncDotPulse(pulse, pulseDur);

            boolean showHeroCta = shouldShowHeroCta(currentSummary, connecting);
            if (showHeroCta) {
                String ctaLabel = heroActionLabel(currentSummary.primaryAction);
                heroCta.setText(ctaLabel);
                heroCta.setContentDescription(ctaLabel);
                heroCta.setVisibility(View.VISIBLE);
            } else {
                heroCta.setVisibility(View.GONE);
            }
        }
    }

    private boolean shouldShowHeroCta(StatusSummary summary, boolean connecting) {
        if (summary == null || !summary.hasPrimaryAction() || connecting) return false;
        if (summary.level == StatusSummary.Level.NORMAL) return false;
        if (summary.primaryAction == StatusSummary.PrimaryAction.OPEN_APP) return false;
        return true;
    }

    private String consumerHeadline(StatusSummary summary) {
        if (summary == null) return "正在检查状态";
        if (summary.primaryAction == StatusSummary.PrimaryAction.GRANT_NOTIFICATION_ACCESS) {
            return "自动切换需要“通知使用权”";
        }
        if (summary.primaryAction == StatusSummary.PrimaryAction.PREPARE_BRIDGE) {
            return "此设备需要额外的兼容设置";
        }
        if (summary.headline.contains("已让出")) {
            return "声音在其他设备";
        }
        if (summary.headline.contains("正在让出")) {
            return "正在交给其他设备…";
        }
        if (summary.headline.contains("控制会话") || summary.headline.contains("直连")) {
            return "正在连接耳机…";
        }
        return summary.headline;
    }

    private String consumerDetail(StatusSummary summary) {
        if (summary == null || summary.detail.isEmpty()) {
            return "连接耳机后可查看电量、切换降噪与自动切换设备。";
        }
        return summary.detail;
    }

    private String heroActionLabel(StatusSummary.PrimaryAction action) {
        if (action == null) return "";
        switch (action) {
            case START_CONTROL: return "连接耳机";
            case ENABLE_HANDOFF: return "开启自动切换";
            case PREPARE_BRIDGE: return "查看兼容方案";
            case GRANT_BLUETOOTH_PERMISSION:
            case GRANT_NOTIFICATION_ACCESS: return "去授权";
            case SELECT_DEVICE: return "选择耳机";
            case MANUAL_HANDOFF: return "切到本机";
            case MANUAL_YIELD: return "交给其他设备";
            default: return action.label;
        }
    }

    private void runHeroAction() {
        if (currentSummary == null || !currentSummary.hasPrimaryAction()) return;
        StatusSummary.PrimaryAction action = currentSummary.primaryAction;
        if (action == StatusSummary.PrimaryAction.PREPARE_BRIDGE) {
            openDeveloperBridge();
        } else if (action == StatusSummary.PrimaryAction.SELECT_DEVICE) {
            openDevicePicker();
        } else {
            actions.runPrimaryAction(action);
        }
    }

    private boolean isKnownPro3(EarbudSnapshot state, String address) {
        if (address == null || address.isEmpty()) return false;
        String key = "known_pro3_" + address.toUpperCase(java.util.Locale.ROOT);
        android.content.SharedPreferences prefs = activity.getSharedPreferences("devices", Context.MODE_PRIVATE);
        if (state != null && state.modelKnown()) {
            boolean pro3 = state.isPro3();
            if (prefs.getBoolean(key, false) != pro3) {
                prefs.edit().putBoolean(key, pro3).apply();
            }
            return pro3;
        }
        return prefs.getBoolean(key, false);
    }

    private void populateSetupSteps(boolean btGranted) {
        setupCard.removeAllViews();
        setupCard.addView(buildSetupStepRow(1, btGranted ? 2 : 1,
                "允许“附近设备”权限", "用于找到并连接已配对的 AirPods", "授权", actions::requestNearby));
        setupCard.addView(buildSetupStepRow(2, btGranted ? 1 : 0,
                "选择你的 AirPods", "请先在系统蓝牙中完成配对", "选择", this::openDevicePicker));
        TextView guideLink = text("不知道怎么配对？查看首次连接教程 ›", 13, t.accent, 600);
        guideLink.setGravity(Gravity.CENTER);
        guideLink.setPadding(dp(12), dp(12), dp(12), dp(8));
        t.makeClickable(guideLink, Color.TRANSPARENT, UiTheme.PILL_RADIUS_DP, () -> showGuide(0));
        setupCard.addView(guideLink, new LinearLayout.LayoutParams(-1, -2));
    }

    private View buildSetupStepRow(int num, int state, String title, String desc, String actionText, Runnable onTap) {
        // state: 0 pending, 1 current, 2 done
        LinearLayout row = horizontal();
        row.setPadding(dp(14), dp(14), dp(14), dp(14));
        if (state == 1) {
            row.setBackground(t.rounded(t.accentTint, 22));
        }

        FrameLayout circle = new FrameLayout(activity);
        int bg = state == 2 ? t.ok : state == 1 ? t.accent : t.surfaceSubtle;
        circle.setBackground(t.oval(bg));
        if (state == 2) {
            circle.addView(iconView(HaloIcons.Kind.CHECK, Color.WHITE, 16),
                    new FrameLayout.LayoutParams(dp(16), dp(16), Gravity.CENTER));
        } else {
            TextView n = text(String.valueOf(num), 14, state == 1 ? t.accentInk : t.muted, 700);
            n.setGravity(Gravity.CENTER);
            circle.addView(n, new FrameLayout.LayoutParams(-1, -1));
        }
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(dp(32), dp(32));
        cp.rightMargin = dp(14);
        row.addView(circle, cp);

        titled(row, title, desc, t.ink);

        if (state == 1) {
            TextView go = text(actionText, 14, t.accent, 650);
            go.setPadding(dp(12), dp(8), dp(8), dp(8));
            t.makeClickable(go, Color.TRANSPARENT, UiTheme.PILL_RADIUS_DP, onTap);
            row.addView(go);
            t.makeClickable(row, t.accentTint, 22, onTap);
        }
        return row;
    }

    private void syncDotPulse(boolean enable, int durationMs) {
        if (enable && ValueAnimator.areAnimatorsEnabled() && statusDot != null) {
            if (dotPulseAnim != null && dotPulseAnim.getDuration() == durationMs / 2) return;
            stopDotPulse();
            dotPulseAnim = ValueAnimator.ofFloat(1f, 0.3f);
            dotPulseAnim.setDuration(durationMs / 2);
            dotPulseAnim.setRepeatMode(ValueAnimator.REVERSE);
            dotPulseAnim.setRepeatCount(ValueAnimator.INFINITE);
            dotPulseAnim.addUpdateListener(a -> {
                if (statusDot != null) statusDot.setAlpha((Float) a.getAnimatedValue());
            });
            dotPulseAnim.start();
        } else {
            stopDotPulse();
            if (statusDot != null) statusDot.setAlpha(1f);
        }
    }

    private void stopDotPulse() {
        if (dotPulseAnim != null) {
            dotPulseAnim.cancel();
            dotPulseAnim = null;
        }
    }

    private void renderBatteries() {
        if (leftCell == null) return;
        EarbudSnapshot state = snapshot;
        boolean ready = state != null && state.ready;
        boolean useBle = bleSnapshot != null && bleSnapshot.hasReading()
                && bleSnapshot.targetAddress.equalsIgnoreCase(target);
        Integer left = ready && state.leftBattery != null ? state.leftBattery
                : (useBle && bleSnapshot.left != null ? bleSnapshot.left : lastLeft);
        Integer right = ready && state.rightBattery != null ? state.rightBattery
                : (useBle && bleSnapshot.right != null ? bleSnapshot.right : lastRight);
        Integer box = ready && state.caseBattery != null ? state.caseBattery
                : (useBle && bleSnapshot.caseBattery != null ? bleSnapshot.caseBattery : lastCase);
        boolean usedBle = useBle && (((!ready || state.leftBattery == null) && bleSnapshot.left != null)
                || ((!ready || state.rightBattery == null) && bleSnapshot.right != null)
                || ((!ready || state.caseBattery == null) && bleSnapshot.caseBattery != null));

        boolean fresh = ready || usedBle;
        leftCell.bind(left, fresh);
        rightCell.bind(right, fresh);
        caseCell.bind(box, fresh);

        if (compactBattery != null) {
            compactBattery.setText("L " + fmtShort(left) + " · R " + fmtShort(right) + " · 盒 " + fmtShort(box));
        }

        boolean any = left != null || right != null || box != null;
        if (usedBle) {
            batteryHint.setVisibility(View.VISIBLE);
            batteryHint.setText("估算电量（约 10% 步进）· 仅供参考");
        } else if (!ready && any) {
            batteryHint.setVisibility(View.VISIBLE);
            batteryHint.setText("电量未更新 · 显示最近一次读数");
        } else {
            batteryHint.setVisibility(View.GONE);
        }
    }

    private static String fmtShort(Integer v) {
        return v == null ? "--" : String.valueOf(v);
    }

    private void renderNoise(EarbudSnapshot state) {
        if (noiseCard == null || noiseSelector == null) return;
        boolean supported = state.supportsSetting(EarbudCommands.LISTENING_MODE);
        noiseCard.setVisibility(supported ? View.VISIBLE : View.GONE);
        if (!supported) return;

        Integer mode = state.value(EarbudCommands.LISTENING_MODE);
        boolean pending = state.pending.contains(EarbudCommands.LISTENING_MODE);
        boolean unconfirmed = state.status != null && state.status.contains("未确认");
        boolean canWrite = EarbudUiPolicy.canWrite(state.ready, mode, pending);

        noiseCard.setAlpha(state.ready ? 1f : 0.55f);
        noiseSelector.bind(mode, canWrite, pending,
                state.supportsListeningMode(EarbudCommands.MODE_ADAPTIVE),
                state.supportsListeningMode(EarbudCommands.MODE_OFF));

        if (pending) {
            styleChip(noiseChip, 1, "等待耳机确认");
        } else if (!state.ready) {
            styleChip(noiseChip, 4, "未连接");
        } else if (mode == null) {
            styleChip(noiseChip, 4, "读取中");
        } else {
            styleChip(noiseChip, 3, modeLabel(mode));
        }

        if (unconfirmed) {
            noiseInlineError.setText("耳机未确认此设置，已恢复为之前的模式");
            noiseInlineError.setVisibility(View.VISIBLE);
            if (!lastNoiseUnconfirmed) {
                noiseSelector.shake();
            }
        } else if (!pending) {
            noiseInlineError.setVisibility(View.GONE);
        }
        lastNoiseUnconfirmed = unconfirmed;
    }

    private void renderAudioBridge() {
        if (handoffCard == null || audioBridge == null) return;
        boolean running = sessionStatus != null && sessionStatus.serviceRunning;
        boolean channelReady = sessionStatus != null && sessionStatus.channelReady;
        boolean autoOn = running && sessionStatus.mode == SessionMode.AUTO_HANDOFF;
        boolean syncOnly = HandoffService.syncOnlyEnabled(activity, target);
        boolean canControl = running && !syncOnly && (channelReady || sessionStatus.fallbackEnabled);
        if (autoSwitchDescription != null) autoSwitchDescription.setText(syncOnly
                ? "开启后仅同步播放状态，由系统和耳机决定是否切换" : "本机播放时自动连过来，暂停后交回其他设备");

        handoffCard.setAlpha(syncOnly || canControl || !running ? 1f : 0.65f);
        if (autoSwitchToggle != null) {
            boolean toggleEnabled = !target.isEmpty();
            autoSwitchToggle.bind(autoOn, toggleEnabled);
        }

        int owner = HaloViews.AudioBridgeView.OWNER_UNKNOWN;
        boolean moving = false;
        if (sessionStatus != null && sessionStatus.audioYieldPending) {
            owner = HaloViews.AudioBridgeView.OWNER_REMOTE;
            moving = true;
        } else if (sessionStatus != null && sessionStatus.audioYielded
                && (audioSnapshot == null || audioSnapshot.a2dpState == SamsungAudioSnapshot.ConnectionState.DISCONNECTED)) {
            owner = HaloViews.AudioBridgeView.OWNER_REMOTE;
        } else if (audioSnapshot != null && SamsungAudioPolicy.isTargetOutputConfirmed(audioSnapshot)) {
            owner = HaloViews.AudioBridgeView.OWNER_HERE;
        } else if (audioSnapshot != null && audioSnapshot.a2dpState == SamsungAudioSnapshot.ConnectionState.CONNECTED) {
            owner = HaloViews.AudioBridgeView.OWNER_HERE;
        } else if (audioSnapshot != null && audioSnapshot.a2dpState == SamsungAudioSnapshot.ConnectionState.DISCONNECTED && running) {
            owner = HaloViews.AudioBridgeView.OWNER_REMOTE;
        }

        audioBridge.bind(owner, moving);

        if (bridgeCaption != null) {
            if (moving) bridgeCaption.setText("正在交给其他设备…");
            else if (owner == HaloViews.AudioBridgeView.OWNER_HERE) bridgeCaption.setText("声音在本机");
            else if (owner == HaloViews.AudioBridgeView.OWNER_REMOTE) bridgeCaption.setText("声音在其他设备");
            else bridgeCaption.setText("未确认声音去向");
        }

        boolean allowHandoffBtn = autoOn && canControl && owner != HaloViews.AudioBridgeView.OWNER_HERE;
        boolean allowYieldBtn = autoOn && canControl && owner == HaloViews.AudioBridgeView.OWNER_HERE;
        setButtonEnabled(btnSwitchHere, allowHandoffBtn);
        setButtonEnabled(btnYieldAway, allowYieldBtn);

        if (keepLocalDesc != null) {
            keepLocalDesc.setText(syncOnly ? "仅同步播放状态时不可用" : autoOn ? "不被其他设备抢走声音" : "开启自动切换设备后可用");
        }
        bindKeepLocal();
    }

    private void setButtonEnabled(View view, boolean enabled) {
        if (view == null) return;
        view.setEnabled(enabled);
        view.setAlpha(enabled ? 1f : 0.40f);
    }

    private void renderTiles(EarbudSnapshot state) {
        if (tilesGrid == null) return;
        boolean showConv = state.supportsSetting(EarbudCommands.CONVERSATION_AWARENESS);
        boolean showPvol = state.supportsSetting(EarbudCommands.PERSONALIZED_VOLUME);
        boolean showEar = state.supportsSetting(EarbudCommands.EAR_DETECTION);
        layoutTiles(showConv, showPvol, showEar);

        bindTile(tileConv, state, EarbudCommands.CONVERSATION_AWARENESS);
        bindTile(tilePvol, state, EarbudCommands.PERSONALIZED_VOLUME);
        bindTile(tileEar, state, EarbudCommands.EAR_DETECTION);
    }

    private void bindTile(HaloViews.FeatureTileView tile, EarbudSnapshot state, int id) {
        if (tile == null) return;
        Boolean val = state.enabled(id);
        boolean pending = state.pending.contains(id);
        boolean canWrite = state.supportsSetting(id) && val != null
                && EarbudUiPolicy.canWrite(state.ready, state.value(id), pending);
        tile.bindToggle(val, canWrite, pending);
    }

    private void renderEarbudSettings(EarbudSnapshot state) {
        if (earbudOneBudSwitch != null) {
            boolean sup = state.supportsSetting(EarbudCommands.ONE_BUD_ANC);
            if (earbudOneBudRow != null) earbudOneBudRow.setVisibility(sup ? View.VISIBLE : View.GONE);
            Boolean val = state.enabled(EarbudCommands.ONE_BUD_ANC);
            boolean pending = state.pending.contains(EarbudCommands.ONE_BUD_ANC);
            earbudOneBudSwitch.bind(val, sup && val != null && EarbudUiPolicy.canWrite(state.ready, state.value(EarbudCommands.ONE_BUD_ANC), pending));
            if (earbudOneBudSub != null) {
                earbudOneBudSub.setText(pending ? "等待耳机确认" : "只戴一只耳机时也开启降噪");
                earbudOneBudSub.setTextColor(pending ? t.warn : t.muted);
            }
        }
        if (earbudSwipeSwitch != null) {
            boolean sup = state.supportsSetting(EarbudCommands.VOLUME_SWIPE);
            if (earbudSwipeRow != null) earbudSwipeRow.setVisibility(sup ? View.VISIBLE : View.GONE);
            Boolean val = state.enabled(EarbudCommands.VOLUME_SWIPE);
            boolean pending = state.pending.contains(EarbudCommands.VOLUME_SWIPE);
            earbudSwipeSwitch.bind(val, sup && val != null && EarbudUiPolicy.canWrite(state.ready, state.value(EarbudCommands.VOLUME_SWIPE), pending));
            if (earbudSwipeSub != null) {
                earbudSwipeSub.setText(pending ? "等待耳机确认" : "上下轻滑耳机柄调节音量");
                earbudSwipeSub.setTextColor(pending ? t.warn : t.muted);
            }
        }
    }

    private void renderSettingsDevice(EarbudSnapshot state) {
        if (settingsDeviceName != null) {
            settingsDeviceName.setText(target.isEmpty() ? "未选择耳机" : actions.deviceName());
        }
        if (settingsDeviceSub != null) {
            String sub = target.isEmpty() ? "点击选择已配对的 AirPods"
                    : state.modelKnown() ? state.model.name + " · 已配对" : "已配对";
            settingsDeviceSub.setText(sub);
        }
    }

    private void renderSettingsPermissions() {
        if (settingsPermsCard == null) return;
        settingsPermsCard.removeAllViews();

        Boolean bt = btFlag != null ? btFlag : (audioSnapshot != null ? Boolean.valueOf(audioSnapshot.permissionGranted) : null);
        Boolean media = mediaFlag != null ? mediaFlag : (capabilities != null ? Boolean.valueOf(mediaGranted) : null);
        Boolean notif = notifFlag;

        ArrayList<String> grantedNames = new ArrayList<>(3);
        int missingCount = 0;

        if (!Boolean.TRUE.equals(bt)) {
            missingCount++;
            addMissingPermRow(settingsPermsCard, "附近设备", "用于找到并连接你的 AirPods", actions::requestNearby);
        } else {
            grantedNames.add("附近设备");
        }
        if (!Boolean.TRUE.equals(media)) {
            missingCount++;
            addMissingPermRow(settingsPermsCard, "通知使用权", "用于感知播放状态，实现自动切换设备", actions::openMediaAccess);
        } else {
            grantedNames.add("通知使用权");
        }
        if (Boolean.FALSE.equals(notif)) {
            missingCount++;
            addMissingPermRow(settingsPermsCard, "通知权限", "用于在通知栏快速查看电量和切换降噪", actions::requestNotifications);
        } else if (Boolean.TRUE.equals(notif)) {
            grantedNames.add("通知");
        }

        LinearLayout summaryRow = listRow(settingsPermsCard);
        if (missingCount == 0) {
            titled(summaryRow, "权限状态", "附近设备、通知使用权与通知均已开启", t.ink);
            TextView okChip = chip("全部就绪");
            styleChip(okChip, 0, "全部就绪");
            summaryRow.addView(okChip);
        } else if (!grantedNames.isEmpty()) {
            String joined = TextUtils.join(" · ", grantedNames);
            TextView label = text(joined, 14, t.muted, 400);
            summaryRow.addView(label, weight());
            TextView okChip = chip("已允许");
            styleChip(okChip, 0, "已允许");
            summaryRow.addView(okChip);
        }
    }

    private void addMissingPermRow(LinearLayout card, String title, String subtitle, Runnable action) {
        LinearLayout row = listRow(card);
        titled(row, title, subtitle, t.ink);
        TextView go = chip("去授权");
        styleChip(go, 1, "去授权");
        row.addView(go);
        t.makeClickable(row, Color.TRANSPARENT, 0, action);
    }

    private void renderDeveloperSession(EarbudSnapshot state, SessionStatus status) {
        if (devModelInfo != null) {
            String m = state.modelIdentityLabel();
            if (!state.version1.isEmpty()) m += "\n固件 " + state.version1;
            devModelInfo.setText(m);
        }
        if (devAacp != null) {
            String ctrl = status != null && status.serviceRunning ? status.controlDescription
                    : (state.status == null ? (state.ready ? "通道就绪" : "未连接") : state.status);
            if (state.status != null && state.status.contains("未确认") && !ctrl.contains(state.status)) {
                ctrl = ctrl + "（" + state.status + "）";
            }
            devAacp.setText(ctrl);
        }
        if (devHandoff != null) {
            String h = status != null ? status.handoffDescription : "关闭";
            if (status != null && !status.handoffNotice.isEmpty()) h = h + "\n" + status.handoffNotice;
            devHandoff.setText(h);
        }
        if (devBleSwitch != null) devBleSwitch.bind(actions.isBleBatteryEnabled(), true);
    }

    private void renderDeveloperFlags() {
        Boolean media = mediaFlag != null ? mediaFlag : (capabilities != null ? Boolean.valueOf(mediaGranted) : null);
        if (devMedia != null) {
            devMedia.setText(media == null ? "未检查" : media ? "已允许" : "未授权（控制可用，自动交接不可用）");
        }
        if (devAutoStart != null) {
            if (autoStartFlag == null) devAutoStart.setText("未检查");
            else if (!autoStartFlag) devAutoStart.setText("未开启");
            else if (Boolean.TRUE.equals(autoStartSuppressedFlag)) devAutoStart.setText("已暂停（手动停止后仅本次暂停）");
            else devAutoStart.setText("已开启");
        }
    }

    private void bindKeepLocal() {
        if (keepLocalSwitch == null) return;
        boolean autoOn = sessionStatus != null && sessionStatus.serviceRunning && sessionStatus.mode == SessionMode.AUTO_HANDOFF;
        boolean available = !HandoffService.syncOnlyEnabled(activity, target);
        keepLocalSwitch.bind(available && HandoffService.keepLocalEnabled(activity, target), available && !target.isEmpty() && autoOn);
    }

    private void bindEarAutoPause() {
        if (earbudAutoPauseSwitch != null) {
            boolean available = !HandoffService.syncOnlyEnabled(activity, target);
            earbudAutoPauseSwitch.bind(available && HandoffService.earAutoPauseEnabled(activity, target), available && !target.isEmpty());
        }
    }

    private void renderSetupAdvice() {
        if (devSetupTitle == null) return;
        ConnectionPolicy.Snapshot state = capabilities != null && target.equalsIgnoreCase(capabilities.targetAddress)
                ? capabilities : null;
        if (directOnlyBuild() && state != null && state.compatibilityRequired) {
            devSetupTitle.setText("此包仅支持直连");
            devSetupHint.setText("当前设备需要额外兼容支持。实验开关无法恢复耳机控制。");
            return;
        }
        devSetupTitle.setText(target.isEmpty() ? "尚未选择耳机" : EarbudUiPolicy.bridgeStatus(state));
        devSetupHint.setText(target.isEmpty() ? "请先允许附近设备权限，并在设置中选择耳机。"
                : EarbudUiPolicy.setupHint(state, sessionStatus, mediaGranted,
                        HandoffService.syncOnlyEnabled(activity, target), CompanionLink.enabled(activity, target)));
    }

    private void bindFallback() {
        renderSetupAdvice();
        boolean syncOnly = HandoffService.syncOnlyEnabled(activity, target);
        setButtonEnabled(devTakeRow, !syncOnly);
        setButtonEnabled(devYieldRow, !syncOnly);
        if (syncOnlySwitch != null) syncOnlySwitch.bind(syncOnly, !target.isEmpty());
        boolean fallback = !target.isEmpty() && CompanionLink.enabled(activity, target);
        boolean auto = sessionStatus != null && sessionStatus.mode == SessionMode.AUTO_HANDOFF;
        if (devDelayBox != null) devDelayBox.setVisibility(fallback && !syncOnly ? View.VISIBLE : View.GONE);
        if (devFallbackTitle != null) {
            String state = target.isEmpty() ? "未选耳机" : syncOnly ? "仅同步期间停用" : !fallback ? "已关闭"
                    : !auto ? "等待自动交接" : sessionStatus.channelReady ? "通道已就绪，待命" : "已开启";
            devFallbackTitle.setText("免 Root 交接实验 · " + state);
        }
        if (devFallbackSwitch != null) {
            devFallbackSwitch.bind(!syncOnly && fallback, !syncOnly && !target.isEmpty());
        }
        if (devIdleSlider != null && devIdleValue != null && devIdleHint != null) {
            int sec = CompanionLink.idleReleaseSeconds(activity);
            int max = CompanionLink.MAX_IDLE_RELEASE_SEC - CompanionLink.MIN_IDLE_RELEASE_SEC;
            devIdleSlider.bind(sec - CompanionLink.MIN_IDLE_RELEASE_SEC, max, true);
            devIdleValue.setText(sec + " 秒");
            devIdleHint.setText(sec <= 2
                    ? "1–2 秒切回最快，切视频或缓冲时可能短暂断开"
                    : "仅用于免 Root 交接。暂停超过此时长后尝试让出耳机（默认 5 秒）");
        }
    }

    void updateLocalVolume() {
        if (localVolumeSlider == null || audio == null) return;
        try {
            int max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
            int current = audio.getStreamVolume(AudioManager.STREAM_MUSIC);
            localVolumeSlider.bind(current, max, !audio.isVolumeFixed());
            if (localVolumeValue != null) {
                localVolumeValue.setText(Math.round(100f * current / Math.max(1, max)) + "%");
            }
        } catch (RuntimeException e) {
            localVolumeSlider.setEnabled(false);
            if (localVolumeValue != null) localVolumeValue.setText("不可用");
        }
    }

    private void toggleEarbudTile(int id) {
        if (snapshot == null) return;
        Boolean current = snapshot.enabled(id);
        if (current == null) return;
        submitEarbudSetting(id, EarbudCommands.booleanValue(!current));
    }

    private void submitEarbudSetting(int id, int value) {
        boolean accepted = actions.setSetting(id, value);
        if (!accepted) {
            showNotice("当前无法更改，请先连接耳机");
            if (id == EarbudCommands.LISTENING_MODE && noiseSelector != null) {
                noiseSelector.shake();
            }
        }
    }

    /** Backwards-compatible helper kept for MainActivity Spinner adapter binding. */
    ArrayAdapter<String> deviceAdapter(List<String> labels) {
        ArrayAdapter<String> adapter = new ArrayAdapter<>(activity, android.R.layout.simple_spinner_item, labels);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        return adapter;
    }

    // ---------------------------------------------------------------- UI PRIMITIVES

    private static String modeLabel(int mode) {
        if (mode == EarbudCommands.MODE_ANC) return "降噪";
        if (mode == EarbudCommands.MODE_TRANSPARENCY) return "通透";
        if (mode == EarbudCommands.MODE_ADAPTIVE) return "自适应";
        if (mode == EarbudCommands.MODE_OFF) return "关闭";
        return "未知";
    }

    private String appVersionName() {
        try {
            PackageInfo info = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
            if (info != null && info.versionName != null && !info.versionName.isEmpty()) {
                return info.versionName;
            }
        } catch (Exception ignored) {}
        return "2.1";
    }

    private String developerBuildLabel() {
        long code = 200L;
        try {
            PackageInfo info = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
            if (info != null) code = info.getLongVersionCode();
        } catch (Exception ignored) {}
        return "LinkPods " + appVersionName() + " · build " + code + " · " + activity.getPackageName();
    }

    private void pulseHighlight(View targetView) {
        if (targetView == null || !ValueAnimator.areAnimatorsEnabled()) return;
        ValueAnimator anim = ValueAnimator.ofFloat(0f, 1f, 0f, 1f, 0f);
        anim.setDuration(1600);
        anim.addUpdateListener(a -> {
            float f = (Float) a.getAnimatedValue();
            int stroke = UiTheme.withAlpha(t.accent, Math.round(220f * f));
            targetView.setBackground(t.outlined(t.surface, stroke, 2.2f, UiTheme.CARD_RADIUS_DP));
        });
        anim.start();
    }

    private TextView text(String value, float sp, int color, int weight) {
        TextView v = new TextView(activity);
        v.setText(value);
        v.setTextSize(sp);
        v.setTextColor(color);
        if (weight != 400) v.setTypeface(t.font(weight));
        v.setGravity(Gravity.CENTER_VERTICAL);
        v.setFontFeatureSettings("kern");
        return v;
    }

    private TextView monoText(String value, float sp, int color) {
        TextView v = text(value, sp, color, 400);
        v.setTypeface(Typeface.MONOSPACE);
        return v;
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(activity);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private LinearLayout horizontal() {
        LinearLayout l = new LinearLayout(activity);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    private LinearLayout.LayoutParams weight() {
        return new LinearLayout.LayoutParams(0, -2, 1f);
    }

    private LinearLayout.LayoutParams cardMargin() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.bottomMargin = dp(12);
        return p;
    }

    private void detach(View v) {
        if (v.getParent() instanceof ViewGroup) ((ViewGroup) v.getParent()).removeView(v);
    }

    private LinearLayout createCard() {
        LinearLayout c = column();
        c.setBackground(t.rounded(t.surface, UiTheme.CARD_RADIUS_DP));
        c.setClipToOutline(true);
        return c;
    }

    private void addGroupTitle(LinearLayout parent, String label) {
        TextView v = text(label, 13, t.muted, 600);
        v.setPadding(dp(16), dp(16), dp(16), dp(8));
        v.setAccessibilityHeading(true);
        parent.addView(v, new LinearLayout.LayoutParams(-1, -2));
    }

    private void addFooterHint(LinearLayout parent, String label) {
        TextView v = text(label, 12, t.muted, 400);
        v.setPadding(dp(16), dp(2), dp(16), dp(10));
        v.setLineSpacing(t.dpf(3), 1f);
        parent.addView(v, new LinearLayout.LayoutParams(-1, -2));
    }

    private void addDivider(LinearLayout card) {
        if (card.getChildCount() == 0) return;
        View d = new View(activity);
        d.setBackgroundColor(t.divider);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, Math.max(1, dp(0.7f)));
        p.leftMargin = dp(20);
        p.rightMargin = dp(20);
        card.addView(d, p);
    }

    private LinearLayout listRow(LinearLayout card) {
        addDivider(card);
        LinearLayout r = horizontal();
        r.setPadding(dp(20), dp(12), dp(16), dp(12));
        r.setMinimumHeight(dp(60));
        card.addView(r, new LinearLayout.LayoutParams(-1, -2));
        return r;
    }

    private TextView[] titled(LinearLayout row, String name, String subtitle, int color) {
        LinearLayout box = column();
        TextView main = text(name, 16, color, 400);
        box.addView(main);
        TextView sub = text(subtitle == null ? "" : subtitle, 12, t.muted, 400);
        sub.setPadding(0, dp(2), dp(8), 0);
        sub.setLineSpacing(t.dpf(2), 1f);
        sub.setVisibility(subtitle == null || subtitle.isEmpty() ? View.GONE : View.VISIBLE);
        box.addView(sub);
        row.addView(box, weight());
        return new TextView[]{main, sub};
    }

    private void addLeadIcon(LinearLayout row, HaloIcons.Kind kind, int fg, int bg) {
        FrameLayout box = new FrameLayout(activity);
        box.setBackground(t.rounded(bg, 12));
        box.addView(iconView(kind, fg, 20), new FrameLayout.LayoutParams(dp(20), dp(20), Gravity.CENTER));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(36), dp(36));
        lp.rightMargin = dp(14);
        row.addView(box, lp);
    }

    private View devActionRow(LinearLayout card, String title, String subtitle, int color, Runnable action) {
        LinearLayout r = listRow(card);
        titled(r, title, subtitle, color);
        t.makeClickable(r, Color.TRANSPARENT, 0, action);
        return r;
    }

    private TextView keyValueRow(LinearLayout card, String key) {
        addDivider(card);
        LinearLayout r = horizontal();
        r.setGravity(Gravity.TOP);
        r.setPadding(dp(20), dp(11), dp(20), dp(11));
        TextView k = text(key, 13, t.muted, 400);
        k.setGravity(Gravity.START | Gravity.TOP);
        r.addView(k, new LinearLayout.LayoutParams(dp(screenWidthDp < 400 ? 112 : 128), -2));
        TextView v = monoText("--", 12, t.ink);
        v.setGravity(Gravity.END | Gravity.TOP);
        v.setLineSpacing(t.dpf(2), 1f);
        v.setTextIsSelectable(true);
        r.addView(v, weight());
        card.addView(r, new LinearLayout.LayoutParams(-1, -2));
        return v;
    }

    private TextView chip(String label) {
        TextView b = text(label, 12.5f, t.muted, 600);
        b.setGravity(Gravity.CENTER);
        b.setPadding(dp(10), dp(4), dp(10), dp(4));
        b.setMaxLines(1);
        b.setBackground(t.rounded(t.surfaceSubtle, UiTheme.PILL_RADIUS_DP));
        return b;
    }

    /** tone: 0 ok, 1 warn, 2 danger, 3 accent, else neutral. */
    private void styleChip(TextView b, int tone, String value) {
        if (b == null) return;
        int fg = tone == 0 ? t.ok : tone == 1 ? t.warn : tone == 2 ? t.danger : tone == 3 ? t.accent : t.muted;
        int bg = tone == 0 ? t.okTint : tone == 1 ? t.warnTint : tone == 2 ? t.dangerTint : tone == 3 ? t.accentTint : t.surfaceSubtle;
        b.setText(value);
        b.setTextColor(fg);
        b.setBackground(t.rounded(bg, UiTheme.PILL_RADIUS_DP));
    }

    private FrameLayout iconButton(HaloIcons.Kind kind, String contentDescription, Runnable onClick) {
        FrameLayout btn = new FrameLayout(activity);
        btn.setContentDescription(contentDescription);
        btn.addView(iconView(kind, t.ink, 24), new FrameLayout.LayoutParams(dp(24), dp(24), Gravity.CENTER));
        t.makeClickable(btn, Color.TRANSPARENT, UiTheme.PILL_RADIUS_DP, onClick);
        UiTheme.attachPressScale(btn, 0.92f);
        return btn;
    }

    private ImageView iconView(HaloIcons.Kind kind, int color, int sizeDp) {
        ImageView iv = new ImageView(activity);
        iv.setImageDrawable(HaloIcons.of(kind, color));
        iv.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return iv;
    }

    private ImageView drawableImage(String name) {
        ImageView iv = new ImageView(activity);
        iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
        iv.setAdjustViewBounds(true);
        int id = activity.getResources().getIdentifier(name, "drawable", activity.getPackageName());
        if (id != 0) iv.setImageResource(id);
        return iv;
    }

    private void addBatteryCell(LinearLayout row, BatteryCell cell, int leftMargin) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1f);
        lp.leftMargin = leftMargin;
        row.addView(cell.box, lp);
    }

    private final class BatteryCell {
        final LinearLayout box;
        final HaloViews.BatteryRingView ring;
        final TextView num;
        final TextView unit;
        final String label;

        BatteryCell(String label, HaloIcons.Kind icon, int bgColor) {
            this.label = label;
            box = column();
            box.setGravity(Gravity.CENTER_HORIZONTAL);
            box.setPadding(dp(8), dp(14), dp(8), dp(12));
            box.setBackground(t.rounded(bgColor, UiTheme.TILE_RADIUS_DP));
            box.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);

            ring = new HaloViews.BatteryRingView(activity, t, icon);
            box.addView(ring, new LinearLayout.LayoutParams(dp(56), dp(56)));

            LinearLayout valRow = horizontal();
            valRow.setGravity(Gravity.CENTER | Gravity.BOTTOM);
            num = text("--", 22, t.muted, 720);
            num.setFontFeatureSettings("tnum");
            num.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            unit = text("%", 13, t.muted, 600);
            unit.setPadding(dp(1), 0, 0, dp(2));
            unit.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            valRow.addView(num);
            valRow.addView(unit);
            LinearLayout.LayoutParams vp = new LinearLayout.LayoutParams(-2, -2);
            vp.topMargin = dp(6);
            box.addView(valRow, vp);

            TextView lbl = text(label, 12, t.muted, 400);
            lbl.setPadding(0, dp(2), 0, 0);
            lbl.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            box.addView(lbl);

            bind(null, false);
        }

        void bind(Integer level, boolean fresh) {
            boolean low = level != null && level <= 20;
            if (level == null) {
                num.setText("--");
                unit.setVisibility(View.GONE);
                num.setTextColor(t.muted);
                ring.bind(null, t.ink3);
            } else {
                num.setText(String.valueOf(level));
                unit.setVisibility(View.VISIBLE);
                int numColor = !fresh ? t.muted : low ? t.danger : t.ink;
                int ringColor = !fresh ? t.ink3 : low ? t.danger : t.ok;
                num.setTextColor(numColor);
                ring.bind(level, ringColor);
            }
            box.setContentDescription(label + "电量" + (level == null ? "未知" : level + "%")
                    + (fresh ? "" : "，当前未更新"));
        }
    }
}
