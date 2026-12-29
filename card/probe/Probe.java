package io.bugcity.slotprobe;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import com.sunmi.pay.hardware.aidl.AidlConstants.CardType;
import com.sunmi.pay.hardware.aidl.AidlConstants.CardExistStatus;
import com.sunmi.pay.hardware.aidl.DeviceProvide;
import com.sunmi.pay.hardware.aidlv2.readcard.ReadCardOptV2;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class Probe extends Instrumentation implements ServiceConnection {
    private final CountDownLatch ready = new CountDownLatch(1);
    private volatile IBinder service;
    private boolean watch;
    public void onCreate(Bundle args) {
        watch = args != null && "yes".equals(args.getString("watch"));
        start();
    }
    public void onServiceConnected(ComponentName name, IBinder binder) {
        service = binder;
        ready.countDown();
    }
    public void onServiceDisconnected(ComponentName name) { service = null; }
    public void onNullBinding(ComponentName name) { ready.countDown(); }
    public void onStart() {
        Context context = getTargetContext();
        boolean bound = false;
        Bundle result = new Bundle();
        int code = 0;
        try {
            Intent intent = new Intent("sunmi.intent.action.PAY_HARDWARE")
                .setPackage("com.sunmi.pay.hardware_v3");
            bound = context.bindService(intent, this, Context.BIND_AUTO_CREATE);
            if (!bound) throw new IllegalStateException("bindService returned false");
            if (!ready.await(8, TimeUnit.SECONDS) || service == null)
                throw new IllegalStateException("No service binder");
            ReadCardOptV2 reader = DeviceProvide.Stub.asInterface(service).getReadCardOptV2();
            if (reader == null) throw new IllegalStateException("No ReadCardOptV2");
            long end = SystemClock.elapsedRealtime() + (watch ? 1800000 : 1500);
            int prev = -1, stable = -1;
            while (SystemClock.elapsedRealtime() < end) {
                int state = reader.getCardExistStatus(CardType.IC.getValue());
                if (state != CardExistStatus.CARD_ABSENT && state != CardExistStatus.CARD_PRESENT)
                    throw new IllegalStateException("getCardExistStatus(IC) returned " + state);
                if (state == prev && state != stable) {
                    Bundle update = new Bundle();
                    String value = state == CardExistStatus.CARD_PRESENT ? "PRESENT" : "ABSENT";
                    update.putString("slot", (stable == -1 ? "INITIAL_" : "") + value);
                    sendStatus(1, update);
                    stable = state;
                }
                prev = state;
                Thread.sleep(300);
            }
            if (stable == -1) throw new IllegalStateException("Unstable slot");
            code = -1;
        } catch (SecurityException | IllegalStateException ex) {
            result.putString("failure", ex.toString());
        } catch (RemoteException | InterruptedException ex) {
            result.putString("failure", ex.getClass().getName());
        } finally {
            if (bound) context.unbindService(this);
            finish(code, result);
        }
    }
}
