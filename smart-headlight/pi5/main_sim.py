"""Симуляция контура без железа: python3 main_sim.py"""
from smart_headlight.control import HeadlightControl
from smart_headlight.fake_detector import moving_target
from smart_headlight.g474_link import G474Link


def main():
    ctl = HeadlightControl()
    link = G474Link()
    t = 0.0
    while t < 2.0:
        cmd = ctl.step(moving_target(t), now=t)
        msg = link.send(cmd)
        if round(t * 30) % 10 == 0:
            print(f"t={t:.2f} {cmd.state:9s} x={cmd.angle_x_deg:+.2f} "
                  f"y={cmd.angle_y_deg:+.2f} beam={cmd.beam_on} {msg.decode().strip()}")
        t += 1 / 30


if __name__ == "__main__":
    main()
