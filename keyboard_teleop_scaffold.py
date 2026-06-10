#!/usr/bin/env python3
"""
Lab 4, Part 2, Option A: keyboard teleoperation scaffold.

Complete the TODOs, then run inside the turbopi container with an
interactive terminal (-it is required for keyboard input):

  docker exec -it --user ubuntu turbopi bash -c \
    'source /opt/ros/humble/setup.bash && \
     source /home/ubuntu/ros2_ws/install/setup.bash && \
     python3 /tmp/keyboard_teleop_scaffold.py'

Suggested keys:
  w/s = forward/backward    a/d = strafe left/right
  q/e = rotate left/right   space = stop    x = quit
  j/l = pan camera          i/k = tilt camera    c = center camera
"""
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
            #         Check tilt direction on your robot: a LOWER pulse
            #         points the camera UP.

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
