package com.hororgame.app;

import android.app.Activity;
import android.content.res.AssetManager;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

public class MainActivity extends Activity implements GLSurfaceView.Renderer {
    static { System.loadLibrary("hororgame"); }
    private static native void nativeInit(AssetManager am);
    private static native void nativeResize(int w, int h);
    private static native void nativeDraw();
    private static native void nativeTouch(int act, int id, float x, float y, int w, int h);

    private GLSurfaceView view;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        hideBars();
        view = new GLSurfaceView(this);
        view.setEGLContextClientVersion(3);
        view.setEGLConfigChooser(8, 8, 8, 8, 24, 0);
        view.setPreserveEGLContextOnPause(true);
        view.setRenderer(this);
        view.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);
        setContentView(view);
    }

    private void hideBars() {
        getWindow().getDecorView().setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    @Override protected void onResume() { super.onResume(); hideBars(); view.onResume(); }
    @Override protected void onPause() { view.onPause(); super.onPause(); }
    @Override public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); if (f) hideBars(); }
    @Override public void onSurfaceCreated(GL10 g, EGLConfig c) { nativeInit(getAssets()); }
    @Override public void onSurfaceChanged(GL10 g, int w, int h) { nativeResize(w, h); }
    @Override public void onDrawFrame(GL10 g) { nativeDraw(); }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        final int w = view.getWidth(), h = view.getHeight(), a = e.getActionMasked();
        if (a == MotionEvent.ACTION_MOVE) {
            for (int i = 0; i < e.getPointerCount(); i++) {
                final int id = e.getPointerId(i);
                final float x = e.getX(i), y = e.getY(i);
                view.queueEvent(() -> nativeTouch(2, id, x, y, w, h));
            }
        } else {
            final int i = e.getActionIndex(), id = e.getPointerId(i);
            final float x = e.getX(i), y = e.getY(i);
            final int code = (a == MotionEvent.ACTION_DOWN || a == MotionEvent.ACTION_POINTER_DOWN) ? 0
                : (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_POINTER_UP) ? 1 : 3;
            view.queueEvent(() -> nativeTouch(code, id, x, y, w, h));
        }
        return true;
    }
}
