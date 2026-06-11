# COSC 3P71 — Lab 4: Remote Access, Teleoperation, and Guarded Control

**Duration:** 2 hours
**Prerequisites:** Labs 1–3 (robot assembly, bring-up, and introductory programming)

---
## Start Here: The Tools You Will Use

This lab uses several tools that may be new to you. Skim this section first; everything here is referenced later, and you can come back to it whenever a command looks mysterious.

### SSH and VNC: two ways into the robot

The robot is a computer (a Raspberry Pi) with no keyboard or monitor of its own. You control it from your laptop in two ways:

- **SSH** gives you a *terminal* on the robot: you type commands on your laptop, they run on the robot. Use PuTTY on Windows, or the `ssh` command on macOS/Linux. This is how you will run scripts.
- **VNC** gives you the robot's *desktop* in a window on your laptop: mouse, icons, everything, as if a monitor were plugged in. Use TigerVNC Viewer. You will need this for the GUI option in Part 2, because the GUI window opens on the robot's screen.

Both were installed in Lab 3. Both need a network path to the robot, which is what Part 1 of this lab improves.

### Docker: the box the robot software lives in

All of the robot's software (ROS 2, the motor drivers, the camera driver) runs inside a **Docker container** named `turbopi`. A container is an isolated mini-Linux with its own files and installed programs, bundled so that everything the robot needs ships together. Think of it as a sealed box running inside the Raspberry Pi.

Three consequences you will run into constantly:

1. **Your scripts must be copied into the box** before they can run there. Copying a file to the robot (with `pscp`/`scp`) puts it on the Raspberry Pi; a second step, `docker cp myfile.py turbopi:/tmp/`, moves it into the container.
2. **Commands meant for the box must be run through `docker exec`**, which means "run this command inside that container":

   ```bash
   docker exec -it --user ubuntu turbopi bash -c '<command to run inside>'
   ```

3. **Two `source` lines come first, every time.** Inside the container, ROS 2 must be loaded into the shell before Python can find it:

   ```bash
   source /opt/ros/humble/setup.bash
   source /home/ubuntu/ros2_ws/install/setup.bash
   ```

   Forgetting these is the single most common error in this course. If Python says it cannot find `rclpy`, this is why.

### ROS 2: how programs talk to the robot

ROS 2 (Robot Operating System) is the framework the robot's software is built on. Its core idea is the **topic**: a named channel that programs publish messages to or subscribe to. The motor controller subscribes to the topic `/cmd_vel`; anything that publishes velocity messages there makes the wheels move. The ultrasonic sensor publishes distances to `/sonar_controller/get_distance`; anything that subscribes there receives them. Your programs in this lab are ROS 2 **nodes**: small Python programs that publish and subscribe. Lab 3 covered this in detail; this lab's Background section has a quick reference.

### Tailscale: reaching the robot from anywhere

Until now you connected to the robot through its own Wi-Fi hotspot, which only works when you are next to it and cuts your laptop off from the internet. **Tailscale** creates a small private network (a "tailnet") over the internet between machines you own. Once the robot and your laptop are both logged into your tailnet, the robot has one stable private address (it starts with `100.`) that works from any network: the lab, home, a coffee shop. Setting this up is Part 1.

### Files in this repository

| File | Purpose |
|------|---------|
| `README.md` | The full lab manual (below) |
| `keyboard_teleop_scaffold.py` | Starting point for Part 2, Option A |
| `gui_teleop_scaffold.py` | Starting point for Part 2, Option B |

---


## Overview

In Lab 3 you ran pre-written scripts that moved the robot through a fixed sequence. In this lab you take live control. You will set up secure remote access to your TurboPi from anywhere, build a teleoperation controller that drives the robot in real time, and then add a sensor-based safety layer that refuses to drive the robot into an obstacle.

The lab follows this progression:

```text
remote access -> manual control -> sensor-aware safety layer
```

By the end you will have a robot you can reach from any network, drive with your keyboard or an on-screen joystick, and trust not to run into a wall even when you tell it to.

---

## Learning Objectives

By the end of this lab you should be able to:

- Connect to the TurboPi remotely using Tailscale
- SSH into the robot using its Tailscale IP address or MagicDNS hostname
- Optionally access the robot's desktop over VNC through Tailscale
- Publish velocity commands to the robot using ROS 2
- Implement teleoperation using `geometry_msgs/msg/Twist` (keyboard or GUI joystick)
- Move the camera pan/tilt servos from your teleop controller
- Read distance data from the ultrasonic sensor
- Prevent unsafe forward movement when an obstacle is detected
- Explain the difference between direct teleoperation and guarded teleoperation

---

## Required Materials

- Your assembled TurboPi robot, charged and powered on
- A USB keyboard, USB mouse, and a monitor with an HDMI input (needed for the initial Wi-Fi setup in Part 1)
- Your laptop with PuTTY (or another SSH client) and TigerVNC Viewer installed (from Lab 3)
- A free Tailscale account (sign up at https://tailscale.com with a Google, Microsoft, or GitHub account)
- A Wi-Fi network with internet access (your instructor will tell you which one to use)
- An obstacle for Part 3 (a textbook, a pencil case, your hand)

---

## Background Concepts

### Quick recap from Lab 3

Your TurboPi runs its robot software inside a Docker container named `turbopi`, which runs **ROS 2 Humble**. Programs communicate over named **topics**. The ones you will use today:

| Topic | Type | Purpose |
|-------|------|---------|
| `/cmd_vel` | `geometry_msgs/msg/Twist` | Velocity commands to the wheels |
| `/ros_robot_controller/pwm_servo/set_state` | `ros_robot_controller_msgs/msg/SetPWMServoState` | Camera pan/tilt servos |
| `/sonar_controller/get_distance` | `std_msgs/msg/Int32` | Ultrasonic distance in **millimetres** |

A `Twist` message has `linear.x` (forward/backward, m/s), `linear.y` (strafe left/right, m/s, mecanum only), and `angular.z` (rotation, rad/s). See the Lab 3 handout for the full reference.

### Teleoperation vs. guarded teleoperation

**Teleoperation** means a human directly drives the robot: your input becomes wheel motion with nothing in between. That is powerful but unsafe, because the robot does exactly what you say, including driving off a table.

**Guarded teleoperation** keeps the human in charge but inserts a safety filter between the human and the motors. The robot still never decides where to go on its own. It only refuses commands that its sensors say are unsafe. This is not autonomy yet; it is a safety layer on top of human control, and it is the first step on the road to autonomy.

---

## Part 1: Tailscale Remote Access

So far you have connected to your robot only through its own Wi-Fi hotspot (AP mode). That works, but it has real limitations: your laptop loses internet while connected to the robot, the connection only works within hotspot range, and every network change means hunting for a new IP address.

**Tailscale** fixes this. It creates a private encrypted network (a "tailnet") between your devices. Once your robot and laptop are both on your tailnet, the robot always has the same private IP address, reachable from any network, anywhere. In robotics development this matters because:

- you stop relying on the robot's local access point
- SSH and VNC work across different networks (lab, home, campus)
- the robot keeps one stable address no matter what Wi-Fi it joins
- you spend less time fighting the network and more time on the robot

### Step 0 — Connect a keyboard, mouse, and monitor to the robot

**Do this first, before anything else.** Plug directly into the Raspberry Pi:

- A USB keyboard
- A USB mouse
- A monitor via HDMI

Power on the robot. After about 30 seconds you will see the robot's desktop appear on the monitor. This direct connection is the most reliable way to configure Wi-Fi and is your recovery method if wireless access ever breaks.

> **Why this matters:** the robot has no keyboard or screen of its own, and all of the wireless setup steps below require you to interact with it. Connecting peripherals directly eliminates any chicken-and-egg dependency on the network.

### Step 1 — Connect the robot to a Wi-Fi network

Tailscale needs internet access, and the robot has none while it is in AP mode (broadcasting its own hotspot). Switch it to **STA mode** so it joins the lab Wi-Fi as a client.

In a terminal on the robot's desktop (right-click the desktop → Open Terminal), edit the Wi-Fi configuration:

```bash
nano /home/pi/hiwonder-toolbox/wifi_conf.py
```

Set the mode to `2` (STA) and fill in the network name and password your instructor gives you:

```python
WIFI_MODE = 2
WIFI_STA_SSID = '<network-name>'
WIFI_STA_PASSWORD = '<network-password>'
```

Save the file (`Ctrl+X`, then `Y`, then `Enter`), then reboot:

```bash
sudo reboot
```

The robot's hotspot will disappear. After it reboots, the monitor will show the desktop again, and the robot will be on the lab Wi-Fi. Connect your laptop to the **same network**.

> **To switch back to AP mode later**, set `WIFI_MODE = 1` again and reboot. Keep a copy of your AP settings commented out so you can restore them easily.

### Step 2 — Install Tailscale on your laptop

While the robot is rebooting, install the Tailscale client on your laptop:

1. Go to https://tailscale.com/download and download the installer for your operating system.
2. Run the installer and sign in with a Google, Microsoft, or GitHub account. This creates your personal tailnet.

Keep Tailscale running on your laptop — you will add the robot to the same tailnet in the next step.

### Step 3 — SSH into the robot and join your tailnet

Once the robot has rebooted, open a terminal on your laptop and connect via SSH. On most networks the hostname works:

```bash
ssh pi@raspberrypi.local
```

If that fails, look at the robot's monitor — the desktop usually shows the IP address, or ask your instructor. Then connect with `ssh pi@<robot-ip>`. The password is `raspberrypi`.

Tailscale is already installed on the robot. In your SSH session, run:

```bash
sudo tailscale up
```

It prints a login URL like `https://login.tailscale.com/a/xxxxxxxxxxxx`. Open that URL in a browser on your laptop, sign in to the **same Tailscale account** you used in Step 2, and approve the device. The SSH command finishes once the robot is registered on your tailnet.

### Step 4 — Verify the connection

On the robot (in your SSH session):

```bash
tailscale status
tailscale ip -4
```

`tailscale status` should list both your robot and your laptop. `tailscale ip -4` prints the robot's tailnet address, which starts with `100.`. You can also confirm both devices appear at https://login.tailscale.com/admin/machines.

### Step 5 — SSH over Tailscale

From your laptop, connect using the Tailscale IP:

```bash
ssh pi@<tailscale-ip>
```

If MagicDNS is enabled on your tailnet (it is on by default), the hostname works too:

```bash
ssh pi@raspberrypi
```

This connection works even when your laptop and robot are on completely different networks. You no longer need the monitor, keyboard, or mouse plugged into the robot after this point — Tailscale is your permanent remote access channel.

### Step 6 (optional) — VNC over Tailscale

Open TigerVNC Viewer and connect to `<tailscale-ip>` instead of the local IP you used in Lab 3. You should see the robot's desktop exactly as before. You will want this working for the GUI teleop option in Part 2.

**Deliverable (Part 1):** A screenshot or copied terminal output showing (a) `tailscale status` on the robot listing both devices, and (b) a successful SSH session into the robot using its Tailscale IP or MagicDNS hostname.

---

## Part 2: Teleoperation

Time to drive. You will write a ROS 2 node that converts live human input into `Twist` messages on `/cmd_vel`, and that can also aim the camera by moving the pan/tilt servos.

Choose **one** of the two options below (or do both):

- **Option A — Keyboard teleop:** runs in your SSH terminal. Simpler code, good if you want to focus on the ROS 2 side.
- **Option B — GUI joystick teleop:** a window with a draggable virtual joystick and buttons, displayed on the robot's desktop over VNC. More code, much nicer to drive.

Both options must support all the mecanum motions: forward, backward, strafe left, strafe right, rotate left, rotate right, and stop.

### Before you start: inspect the topics

In a shell inside the container (see the Lab 3 Quick Reference for `docker exec`), confirm the topics exist:

```bash
ros2 topic list
ros2 topic info /cmd_vel
```

You can watch your own commands while testing by running this in a second terminal:

```bash
ros2 topic echo /cmd_vel
```

### Safety rules for live driving

- Start with the robot **on the floor** in an open area, never on a desk.
- Keep speeds low: `linear` at or below **0.15 m/s** and `angular` at or below **1.5 rad/s** until everything works.
- Publish a zero `Twist` when your program exits, no matter how it exits. A `try/finally` block is the standard way.
- A teleop node should keep publishing its current command at a steady rate (10–20 Hz) rather than only when input changes, and it should automatically stop if input goes quiet.

### The camera pan/tilt servos

Recall from Lab 3: the camera sits on two PWM servos, **servo 2 = pan** (left/right) and **servo 1 = tilt** (up/down). Positions are pulse widths from about **1000** to **2000** microseconds, with **1500** centered. Your teleop controller should let the operator nudge the camera in steps (about 50 microseconds per step works well) and re-center it. Keep track of the current position of each servo in your program, add or subtract the step, **clamp to the 1000–2000 range**, and publish a `SetPWMServoState` message exactly as in Lab 3's `robot_servo.py`.

Two practical notes:

- **Verify directions on your hardware.** On our TurboPis a larger pan pulse turns the camera left, and a **lower** tilt pulse points the camera **up**. If your camera moves the wrong way, flip the sign of your step.
- **Holding a control should keep the camera moving.** Do not rely on keyboard auto-repeat; it does not arrive reliably over VNC. Instead, track whether the control is currently held (set a direction variable on press, clear it on release) and step the servo from a repeating loop while the variable is set. In the GUI option this is a `root.after()` loop; in the keyboard option held keys repeat naturally in the terminal.

### Option A: Keyboard teleop

Use this key mapping (feel free to adjust, but document yours for yourself):

```text
w = forward          s = backward
a = strafe left     d = strafe right
q = rotate left     e = rotate right
space = stop        x = quit
j / l = pan camera left / right
i / k = tilt camera up / down
c = center camera
```

Reading single keypresses in a terminal requires switching the terminal out of line-buffered mode. Here is a scaffold that handles the terminal plumbing for you. The parts marked `TODO` are yours:

```python
#!/usr/bin/env python3
import sys, select, termios, tty, time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from ros_robot_controller_msgs.msg import SetPWMServoState, PWMServoState

LINEAR_SPEED = 0.15     # m/s
ANGULAR_SPEED = 1.5     # rad/s
KEY_TIMEOUT = 0.5       # auto-stop after this long with no key

def get_key(timeout):
    """Return one character, or '' if no key arrives within timeout seconds."""
    ready, _, _ = select.select([sys.stdin], [], [], timeout)
    return sys.stdin.read(1) if ready else ''

def main():
    rclpy.init()
    node = Node('keyboard_teleop')
    cmd_pub = node.create_publisher(Twist, '/cmd_vel', 10)
    servo_pub = node.create_publisher(
        SetPWMServoState, '/ros_robot_controller/pwm_servo/set_state', 10)

    old_settings = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin.fileno())   # one key at a time, no Enter needed

    twist = Twist()
    last_key_time = 0.0
    try:
        while True:
            key = get_key(0.1)
            if key == 'x':
                break

            # TODO 1: if key is one of w/s/a/d/q/e, set twist.linear.x,
            #         twist.linear.y, twist.angular.z accordingly and
            #         record time.time() in last_key_time.
            # TODO 2: if key is space, set twist = Twist() (all zeros).
            # TODO 3: if key is j/l/i/k/c, update your stored pan/tilt
            #         values, clamp to 1000..2000, and publish a
            #         SetPWMServoState message (see Lab 3 robot_servo.py).

            # Auto-stop if no movement key has arrived recently
            if time.time() - last_key_time > KEY_TIMEOUT:
                twist = Twist()

            cmd_pub.publish(twist)
    finally:
        cmd_pub.publish(Twist())        # always stop the robot on exit
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
```

**Running it:** copy the script to the robot and into the container as in Lab 3, then run it with an **interactive** terminal. The `-it` flags matter; without them keyboard input never reaches your program:

```bash
docker exec -it --user ubuntu turbopi bash -c \
  'source /opt/ros/humble/setup.bash && \
   source /home/ubuntu/ros2_ws/install/setup.bash && \
   python3 /tmp/keyboard_teleop.py'
```

### Option B: GUI joystick teleop

In this option your controller is a window on the robot's desktop, which you see and click through VNC. It has:

- a **virtual joystick**: drag the knob up/down for forward/backward (`linear.x`) and left/right to strafe (`linear.y`); releasing it stops the robot
- **Rotate Left / Rotate Right buttons** that turn the robot while held (`angular.z`)
- a **STOP** button
- **camera buttons** (and/or arrow keys) for pan/tilt, plus a center button
- optionally, a **speed slider**

We use `tkinter`, Python's built-in GUI toolkit, which is already installed in the container. Three concepts are enough: widgets are created and placed in the window, callbacks run when the user interacts with a widget, and `root.after(ms, fn)` schedules a function to run repeatedly inside the GUI's event loop (that is where you publish to `/cmd_vel` at a steady rate).

**One-time display setup:** the container is allowed to draw on the robot's screen only after you permit it. In a terminal **on the robot's desktop** (over VNC, not inside the container), run:

```bash
xhost +local:
```

Repeat this after every robot reboot.

Scaffold (the `TODO` parts are yours):

```python
#!/usr/bin/env python3
import threading
import tkinter as tk
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from ros_robot_controller_msgs.msg import SetPWMServoState, PWMServoState

MAX_LINEAR = 0.15        # m/s at full joystick deflection
MAX_ANGULAR = 1.5        # rad/s while a rotate button is held
PUBLISH_PERIOD_MS = 50   # 20 Hz
JOY_SIZE = 240           # joystick canvas size in pixels
KNOB_RADIUS = 24

class TeleopGUI:
    def __init__(self, node, cmd_pub):
        self.node = node
        self.cmd_pub = cmd_pub
        self.joy_x = 0.0    # -1..1, right positive
        self.joy_y = 0.0    # -1..1, up positive
        self.turn = 0.0     # -1, 0, or 1 while a rotate button is held

        self.root = tk.Tk()
        self.root.title("TurboPi Teleop")

        # --- virtual joystick canvas ---
        self.canvas = tk.Canvas(self.root, width=JOY_SIZE, height=JOY_SIZE,
                                bg='white')
        self.canvas.pack(padx=10, pady=10)
        c = JOY_SIZE / 2
        self.canvas.create_oval(10, 10, JOY_SIZE - 10, JOY_SIZE - 10,
                                outline='gray')
        self.knob = self.canvas.create_oval(
            c - KNOB_RADIUS, c - KNOB_RADIUS,
            c + KNOB_RADIUS, c + KNOB_RADIUS, fill='steelblue')
        self.canvas.bind('<ButtonPress-1>', self.on_drag)
        self.canvas.bind('<B1-Motion>', self.on_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_release)

        # TODO 1: add Rotate Left / Rotate Right buttons. Bind
        #         <ButtonPress-1> to set self.turn = +1 or -1 and
        #         <ButtonRelease-1> to set self.turn = 0, so the robot
        #         turns only while the button is held.
        # TODO 2: add a STOP button that zeroes joy_x, joy_y and turn.
        # TODO 3: add camera pan/tilt buttons (and arrow-key bindings)
        #         that publish SetPWMServoState messages, stepping the
        #         servos by ~50 and clamping to 1000..2000. To support
        #         press-and-hold, bind <ButtonPress-1>/<KeyPress> to set
        #         a direction variable and <ButtonRelease-1>/<KeyRelease>
        #         to clear it, then step the servo in a repeating
        #         root.after() loop while the variable is set (do not
        #         rely on key auto-repeat; it is unreliable over VNC).
        #         Check tilt direction on your robot: a LOWER pulse
        #         points the camera UP.

        self.publish_loop()

    def on_drag(self, event):
        c = JOY_SIZE / 2
        usable = c - 10 - KNOB_RADIUS
        dx = max(-1.0, min(1.0, (event.x - c) / usable))
        dy = max(-1.0, min(1.0, (event.y - c) / usable))
        self.joy_x = dx
        self.joy_y = -dy    # screen y grows downward; forward is up
        # move the knob to follow the mouse
        self.canvas.coords(self.knob,
                           c + dx * usable - KNOB_RADIUS,
                           c + dy * usable - KNOB_RADIUS,
                           c + dx * usable + KNOB_RADIUS,
                           c + dy * usable + KNOB_RADIUS)

    def on_release(self, event):
        self.joy_x = self.joy_y = 0.0
        c = JOY_SIZE / 2
        self.canvas.coords(self.knob, c - KNOB_RADIUS, c - KNOB_RADIUS,
                           c + KNOB_RADIUS, c + KNOB_RADIUS)

    def publish_loop(self):
        msg = Twist()
        # TODO 4: fill in msg from self.joy_x, self.joy_y, self.turn.
        #         Think carefully about signs: joystick up must be
        #         +linear.x, joystick LEFT must be +linear.y.
        self.cmd_pub.publish(msg)
        self.root.after(PUBLISH_PERIOD_MS, self.publish_loop)

def main():
    rclpy.init()
    node = Node('gui_teleop')
    cmd_pub = node.create_publisher(Twist, '/cmd_vel', 10)
    threading.Thread(target=rclpy.spin, args=(node,), daemon=True).start()

    gui = TeleopGUI(node, cmd_pub)
    try:
        gui.root.mainloop()
    finally:
        cmd_pub.publish(Twist())   # always stop the robot on exit
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
```

**Running it:** copy the script in as usual, make sure you ran `xhost +local:` on the robot's desktop, then:

```bash
docker exec --user ubuntu -e DISPLAY=:0 turbopi bash -c \
  'source /opt/ros/humble/setup.bash && \
   source /home/ubuntu/ros2_ws/install/setup.bash && \
   python3 /tmp/gui_teleop.py'
```

The window appears on the robot's desktop in your VNC session. Drag the knob gently and watch the robot follow.

**Deliverable (Part 2):** A working teleop controller (keyboard or GUI) that drives the robot in all six mecanum motions, stops reliably, and can aim the camera with the pan/tilt servos. Demonstrate it to the TA and include a short written explanation of how your inputs map to robot motion (which key or gesture produces which `Twist` fields).

---

## Part 3: Guarded Teleoperation with the Ultrasonic Sensor

Your teleop controller currently trusts you completely. Drive it at a wall and it will hit the wall. In this part you insert a safety filter so the command pipeline becomes:

```text
human input -> desired velocity -> ultrasonic safety check -> published velocity
```

The human stays in control. The filter only intervenes when a forward command would be unsafe.

### Step 1 — Find and watch the sensor

The ultrasonic sensor publishes the distance to the nearest object in front of the robot. Confirm the topic and watch it live:

```bash
ros2 topic list
ros2 topic info /sonar_controller/get_distance
ros2 topic echo /sonar_controller/get_distance
```

Move your hand toward the sensor and watch the number fall. Note the **units are millimetres**, and note what the sensor reports when nothing is in front of it.

### Step 2 — Choose a safety threshold

Pick a threshold distance, for example **200 mm (20 cm)**. Closer than this, forward motion is forbidden. Think about stopping distance: at 0.15 m/s the robot travels 15 cm every second, so a threshold that is too small will not stop it in time.

### Step 3 — Subscribe and store the latest reading

In your teleop node, add a subscription and keep the most recent value in a variable:

```python
from std_msgs.msg import Int32

# in your setup code:
self.distance_mm = None
node.create_subscription(Int32, '/sonar_controller/get_distance',
                         self.sonar_callback, 10)

def sonar_callback(self, msg):
    self.distance_mm = msg.data
```

One wrinkle depending on your Part 2 option:

- **Keyboard (Option A):** your main loop must give ROS a chance to deliver callbacks. Call `rclpy.spin_once(node, timeout_sec=0.0)` once per loop iteration.
- **GUI (Option B):** the scaffold already spins the node in a background thread, so callbacks just arrive. No change needed.

### Step 4 — Filter the command before publishing

Wherever your code publishes to `/cmd_vel`, filter the desired `Twist` first. The required behavior:

- If the distance is **greater** than the threshold, pass the command through unchanged.
- If the distance is **below** the threshold, block forward motion: clamp `linear.x` so it cannot be positive.
- **Stop always works.** Reverse always works. Turning and strafing are allowed (you may implement stricter behavior if you justify it).
- When a forward command is blocked, tell the operator. Print a warning like:

```text
Obstacle detected at 12 cm. Forward motion blocked.
```

(In the GUI option, a red status label is even better than a printout. Rate-limit terminal warnings so they do not flood the screen.)

Keep the filter to a few lines. A function that takes the desired `Twist` and returns a safe `Twist` keeps the logic in one place and easy to test.

### Step 5 — Prove it works

1. Drive normally in open space: everything should feel identical to Part 2.
2. Place an obstacle about 50 cm in front of the robot and drive forward slowly. The robot must stop on its own at your threshold and your warning must appear, **while you are still commanding forward**.
3. With the obstacle still close, confirm you can reverse, strafe, and rotate away.

Remember: this is not autonomy. The robot never chooses where to go. It only vetoes one specific unsafe command. Next lab builds on exactly this idea.

**Deliverable (Part 3):** A guarded teleop controller that refuses to drive forward into an obstacle. Demonstrate to the TA: normal driving with a clear path, automatic blocking (with warning) at the threshold, and escaping by reversing or turning.

---

## Testing and Demonstration

Run through this checklist before calling the TA over:

- [ ] `tailscale status` on the robot lists your laptop, and you can SSH via the Tailscale address
- [ ] Teleop drives all six motions: forward, backward, strafe both ways, rotate both ways
- [ ] Releasing all input stops the robot within half a second
- [ ] Camera pan/tilt responds to your controls and can be re-centered
- [ ] `ros2 topic echo /cmd_vel` shows your commands while you drive
- [ ] With a clear path, guarded teleop drives normally
- [ ] With an obstacle inside the threshold, forward is blocked and the warning appears
- [ ] Stop, reverse, strafe, and rotate still work while blocked
- [ ] Closing or quitting your program leaves the robot stopped

---

## Troubleshooting

**Tailscale device does not appear online.** The robot has no internet. Check that STA mode worked: `iwconfig` or `ip addr` on the robot should show it joined your Wi-Fi, and `ping 1.1.1.1` should succeed. If `tailscale up` printed nothing, run `sudo tailscale up` again and complete the browser login within a few minutes.

**SSH connection refused or timed out.** Confirm the address: `tailscale ip -4` on the robot (over VNC if needed) and make sure the Tailscale client on your laptop is running and logged in to the same account. `tailscale ping <robot>` from your laptop tests the tailnet link specifically.

**`ros2 topic list` only shows `/parameter_events` and `/rosout` — none of the robot topics appear.** The robot's startup nodes are running but their internal communication state has gone stale, which can happen after the robot has been powered on for a long time without a restart. Restart the bringup to fix it:

```bash
docker exec turbopi bash -c 'pkill -f "ros2 launch bringup"'
docker exec --user ubuntu turbopi bash -c \
  'source /home/ubuntu/ros2_ws/.robotrc 2>/dev/null; \
   nohup ros2 launch bringup bringup.launch.py > /tmp/bringup.log 2>&1 &'
```

Wait about 10 seconds for all nodes to come up, then run `ros2 topic list` again. You should see the full list including `/cmd_vel`, `/sonar_controller/get_distance`, `/image_raw`, and others.

**ROS 2 topic not found.** You are probably outside the container, or forgot the two `source` lines. Open a container shell as in Lab 3 and check `ros2 topic list` again.

**`/cmd_vel` publishes but the robot does not move.** Check the battery level, check that wheels are free to turn, and verify your speeds are not absurdly small (0.01 m/s barely turns the wheels). Confirm with `ros2 topic echo /cmd_vel` that your values are what you intended.

**Keyboard input does not work in the terminal.** You ran `docker exec` without `-it`. Keyboard teleop needs a real interactive terminal. Also note the keyboard option cannot be run from inside a VNC desktop terminal launcher that lacks focus; SSH is the reliable route.

**GUI window does not appear / "couldn't connect to display".** Run `xhost +local:` in a terminal on the robot's desktop (VNC), then relaunch. This must be redone after each reboot. Also confirm you passed `-e DISPLAY=:0` to `docker exec`.

**Ultrasonic topic cannot be found.** Run `ros2 topic list | grep -i sonar` inside the container. If it is genuinely missing, the sensor driver did not start; reboot the robot and check again.

**Sensor values seem noisy or inconsistent.** Ultrasonic sensors are noisy near range limits and on soft or angled surfaces. Test against a flat, hard surface (a book held square to the sensor). If needed, average the last few readings instead of using each raw value.

**Robot moves too fast.** Lower your speed constants. There is no prize for fast teleop, and Part 3 thresholds assume slow driving.

**Forward movement is blocked all the time.** Echo the sensor topic and read the actual numbers. Common causes: comparing centimetres to millimetres (the topic is in mm), a threshold far larger than intended, or something (a cable, your hand) permanently in front of the sensor.

---

## Reflection Questions

Answer briefly in your submission:

1. Why is Tailscale useful for robot development compared to the robot's own access point?
2. What information is contained in a `Twist` message, and which fields does a mecanum robot use that a normal differential-drive robot cannot?
3. Why is direct teleoperation potentially unsafe even with a careful human driver?
4. What is the difference between teleoperation and autonomy? Where does guarded teleoperation sit between them?
5. Why should stop and reverse still work when an obstacle is detected?
6. What limitations does ultrasonic guarded control have? Describe at least two situations where your safety filter would fail to prevent a collision.

---

## Submission Checklist

- [ ] Part 1 evidence: `tailscale status` output and an SSH session over Tailscale (screenshot or copied text)
- [ ] Your teleop source code (keyboard or GUI), commented
- [ ] Your guarded teleop source code
- [ ] A short explanation of your input-to-motion mapping
- [ ] Your chosen safety threshold and one sentence justifying it
- [ ] Answers to the six reflection questions
- [ ] In-lab demonstration completed (TA sign-off)

---

## Optional Extensions

If you finish early, try any of these:

- **Speed modes:** slow, medium, and fast settings (keys 1/2/3, or a slider in the GUI)
- **Deadman switch:** the robot only moves while a specific key or mouse button is actively held
- **Blocked-command log:** record every blocked command with a timestamp and the measured distance, and print a summary on exit
- **Graduated slowdown:** instead of a hard block, scale forward speed down smoothly as the obstacle gets closer
- **Side guard:** if you mount additional sensors, block strafing toward a side obstacle too
- **Camera-assisted driving:** show the live camera feed (`/image_raw`) inside your GUI next to the joystick
- **Looking ahead:** in the next lab, guarded teleop becomes autonomous obstacle avoidance. Think about what replaces the human in your pipeline diagram.
