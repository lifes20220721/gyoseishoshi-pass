package com.gyoseishoshipass.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Toast;

/** Handles only the dedicated related-app link; ordinary TWA links are unaffected. */
public final class RelatedStoreActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            if (!Intent.ACTION_VIEW.equals(getIntent().getAction())) return;
            StorePageLauncher.open(getIntent().getDataString(), (url, targetPackage) -> {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                if (targetPackage != null) intent.setPackage(targetPackage);
                try {
                    startActivity(intent);
                } catch (ActivityNotFoundException missing) {
                    throw new StorePageLauncher.NoHandler(missing);
                }
            });
        } catch (IllegalArgumentException invalid) {
            // Reject externally supplied URLs rather than turning this into a URL launcher.
        } catch (RuntimeException unavailable) {
            Toast.makeText(this, "Google Playのページを開けませんでした。", Toast.LENGTH_SHORT).show();
        } finally {
            finish();
        }
    }
}
