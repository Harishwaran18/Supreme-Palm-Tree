# Android setup

PalmLink talks to the phone the same way `adb` does. You need to unlock developer options once,
then authorise your computer.

## 1. Enable developer options

1. Open **Settings → About phone**.
2. Tap **Build number** seven times. Enter your PIN if asked.
3. Go back to **Settings → System → Developer options** (the path varies by vendor).

## 2. Enable USB debugging

1. In **Developer options**, turn on **USB debugging**.
2. Connect the phone to the computer with a data cable (some cables are charge-only).
3. On the phone, tap **Allow** on the *Allow USB debugging?* dialog. Tick *Always allow from this
   computer*.

Verify from a terminal:

```bash
adb devices
# R58M12345   device
```

If the state says `unauthorized`, unlock the phone and accept the dialog. If it says `offline`,
run `adb kill-server && adb start-server` and reconnect.

## 3. Wireless ADB

### Android 11+ (pairing code)

1. Phone: **Developer options → Wireless debugging → On**.
2. Tap **Pair device with pairing code**. Note the `IP:PORT` and the six digit code.
3. In PalmLink, open **Connect over Wi-Fi** and use the *Pairing address* and *Pairing code* forms.
4. Then connect using the `IP:PORT` shown on the *Wireless debugging* screen (it is a different
   port from the pairing one).

From the CLI:

```bash
adb pair 192.168.1.42:37123 123456
adb connect 192.168.1.42:5555
```

### Android 10 and older

```bash
adb tcpip 5555
adb connect 192.168.1.42:5555
```

## 4. Per-OEM notes

| Vendor | Notes |
| --- | --- |
| Samsung (One UI) | `dumpsys notification` output differs slightly; the parser is tolerant. Some builds restrict `content query` for SMS. |
| Xiaomi / Redmi (MIUI) | Enable **USB debugging (Security settings)** as well, otherwise input injection is blocked. |
| Oppo / Realme / OnePlus | Disable **Disable permission monitoring** in Developer options if `input` fails. |
| Huawei / Honor | Notification dump may omit titles until the app has posted once. |
| Pixel / AOSP | Everything works; `cmd telecom` supports answer/end/mute/speaker. |

## 5. Call audio on the laptop

ADB carries control traffic, not call audio. To hear calls through the laptop:

1. Pair the phone with the laptop over Bluetooth (phone → Settings → Bluetooth).
2. On the laptop, pick the phone as the output and input device for the *Headset* profile.
3. Start or answer the call; Android routes audio to the paired headset (your laptop).
4. Use PalmLink for caller ID, answer and hangup.

Bluetooth HFP is mono and narrowband by design; that is a limitation of the call profile, not of
PalmLink.

## 6. Useful adb commands

```bash
adb devices -l                 # list devices with model names
adb -s SERIAL shell getprop    # all system properties
adb -s SERIAL shell wm size    # screen resolution
adb -s SERIAL shell dumpsys telephony.registry | grep mCallState
adb -s SERIAL shell dumpsys notification --noredact | head -50
adb -s SERIAL exec-out screencap -p > screen.png
adb -s SERIAL shell cmd -l     # shell commands this ROM supports
```

## 7. Removing access

```bash
adb kill-server
```

On the phone: **Developer options → Revoke USB debugging authorisations**. Turn off *Wireless
debugging* when you are not using it.
