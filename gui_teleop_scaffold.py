#!/usr/bin/env python3
"""
Lab 4, Part 2, Option B: GUI joystick teleoperation scaffold.

Complete the TODOs, then run inside the turbopi container. The window
opens on the ROBOT's desktop, so connect with VNC to see it, and run
`xhost +local:` once per boot in a terminal on the robot's desktop first.

  docker exec --user ubuntu -e DISPLAY=:0 turbopi bash -c \
    'source /opt/ros/humble/setup.bash && \
     source /home/ubuntu/ros2_ws/install/setup.bash && \
     python3 /tmp/gui_teleop_scaffold.py'
"""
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
