package com.gyoseishoshipass.app;

/** Related-app dispatch policy; independent of Android for executable JVM tests. */
public final class StorePageLauncher {
    public static final String ENTRY_URI = "gyoseishoshipass-store://related-app/shihoshoshi";
    public static final String STORE_URL = "https://play.google.com/store/apps/details?id=com.shihoshoshipass.app";
    private StorePageLauncher() {}

    public interface Starter { void start(String url, String targetPackage); }
    public static final class NoHandler extends RuntimeException {
        public NoHandler(Throwable cause) { super(cause); }
    }

    public static String open(String entryUri, Starter starter) {
        if (!ENTRY_URI.equals(entryUri)) throw new IllegalArgumentException("Unsupported related-app link");
        try {
            starter.start(STORE_URL, "com.android.vending");
            return "play-store";
        } catch (NoHandler missing) {
            starter.start(STORE_URL, null);
            return "https";
        }
    }
}
