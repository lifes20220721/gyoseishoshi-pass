"""Execute the actual store Activity and policy in a JVM with narrow Android API doubles."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = Path(os.environ.get('JAVA_HOME', '/workspace/.tooling/jdk17')) / 'bin'
SOURCES = ROOT / 'app/src/main/java/com/gyoseishoshipass/app'
STUBS = {
 'android/os/Bundle.java': 'package android.os; public class Bundle {}',
 'android/net/Uri.java': '''package android.net;
public final class Uri { private String value; private Uri(String v){value=v;}
public static Uri parse(String value){return new Uri(value);} public String toString(){return value;} }''',
 'android/content/ActivityNotFoundException.java': '''package android.content;
public class ActivityNotFoundException extends RuntimeException {}''',
 'android/content/Intent.java': '''package android.content;
import android.net.Uri;
public class Intent {
 public static final String ACTION_VIEW="android.intent.action.VIEW";
 private String action, target; private Uri uri;
 public Intent(String a, Uri u){action=a;uri=u;}
 public Intent setPackage(String p){target=p;return this;}
 public String getAction(){return action;} public String getDataString(){return uri==null?null:uri.toString();}
 public String getPackage(){return target;}
}''',
 'android/app/Activity.java': '''package android.app;
import android.os.Bundle; import android.content.*; import java.util.*;
public class Activity {
 public Intent input; public final List<Intent> calls=new ArrayList<>();
 public boolean missingStore, missingAll, securityFailure, finished;
 protected void onCreate(Bundle b){} public Intent getIntent(){return input;}
 public void startActivity(Intent i){calls.add(i);
  if(securityFailure)throw new SecurityException("blocked");
  if(missingAll || (missingStore && i.getPackage()!=null))throw new ActivityNotFoundException();
 }
 public void finish(){finished=true;}
}''',
 'android/widget/Toast.java': '''package android.widget;
import android.app.Activity;
public class Toast { public static final int LENGTH_SHORT=0; public static int shown;
 public static Toast makeText(Activity a,String s,int n){return new Toast();} public void show(){shown++;} }''',
 'com/gyoseishoshipass/app/StoreLinksTest.java': '''package com.gyoseishoshipass.app;
import android.content.Intent; import android.net.Uri; import android.widget.Toast;
public class StoreLinksTest {
 static RelatedStoreActivity activity(String action, String uri){
  RelatedStoreActivity a=new RelatedStoreActivity(); a.input=new Intent(action,uri==null?null:Uri.parse(uri)); return a;
 }
 static void check(boolean ok){if(!ok)throw new AssertionError();}
 public static void main(String[] args){
  RelatedStoreActivity store=activity(Intent.ACTION_VIEW,StorePageLauncher.ENTRY_URI);
  store.onCreate(null); check(store.finished && store.calls.size()==1);
  check("com.android.vending".equals(store.calls.get(0).getPackage()));
  check(StorePageLauncher.STORE_URL.equals(store.calls.get(0).getDataString()));
  check(Intent.ACTION_VIEW.equals(store.calls.get(0).getAction()));

  RelatedStoreActivity noStore=activity(Intent.ACTION_VIEW,StorePageLauncher.ENTRY_URI); noStore.missingStore=true;
  noStore.onCreate(null); check(noStore.finished && noStore.calls.size()==2);
  check("com.android.vending".equals(noStore.calls.get(0).getPackage()));
  check(noStore.calls.get(1).getPackage()==null);
  check(noStore.calls.get(0).getDataString().equals(noStore.calls.get(1).getDataString()));

  RelatedStoreActivity blocked=activity(Intent.ACTION_VIEW,StorePageLauncher.ENTRY_URI); blocked.securityFailure=true;
  int shown=Toast.shown; blocked.onCreate(null); check(blocked.finished && blocked.calls.size()==1 && Toast.shown==shown+1);

  RelatedStoreActivity noHandler=activity(Intent.ACTION_VIEW,StorePageLauncher.ENTRY_URI); noHandler.missingAll=true;
  shown=Toast.shown; noHandler.onCreate(null); check(noHandler.finished && noHandler.calls.size()==2 && Toast.shown==shown+1);

  for(String bad:new String[]{null,"https://example.com/","gyoseishoshipass-store://related-app/unknown",StorePageLauncher.ENTRY_URI+"?url=https://example.com",StorePageLauncher.ENTRY_URI+"#fragment"}){
   RelatedStoreActivity invalid=activity(Intent.ACTION_VIEW,bad); invalid.onCreate(null); check(invalid.finished && invalid.calls.isEmpty());
  }
  RelatedStoreActivity otherAction=activity("OTHER_ACTION",StorePageLauncher.ENTRY_URI); otherAction.onCreate(null);
  check(otherAction.finished && otherAction.calls.isEmpty());
  System.out.println("6 native store dispatch scenarios passed (including 5 rejected URI variants)");
 }
}'''
}

class StoreLinksTest(unittest.TestCase):
    def test_actual_activity_and_policy(self):
        with tempfile.TemporaryDirectory(prefix='pass-store-links-') as folder:
            base=Path(folder)
            for name,body in STUBS.items():
                p=base/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(body)
            subprocess.run([str(JAVA/'javac'),'-d',str(base),*map(str,base.rglob('*.java')),
                            str(SOURCES/'StorePageLauncher.java'),str(SOURCES/'RelatedStoreActivity.java')],check=True,capture_output=True)
            result=subprocess.run([str(JAVA/'java'),'-ea','-cp',str(base),'com.gyoseishoshipass.app.StoreLinksTest'],check=True,capture_output=True,text=True)
            self.assertIn('6 native store dispatch scenarios passed',result.stdout)
            print(result.stdout.strip())

if __name__=='__main__': unittest.main()
