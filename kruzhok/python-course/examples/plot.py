"""4.1 График 100 точек. matplotlib ставится отдельно, на слабом ПК можно CSV+LibreOffice."""
import argparse,json
from common import add_port_args, open_serial, read_line
def main():
    p=argparse.ArgumentParser(); add_port_args(p); p.add_argument("--points",type=int,default=100)
    a=p.parse_args(); ser=open_serial(a); vals=[]
    while len(vals)<a.points:
        line=read_line(ser)
        if line is None: continue
        try: vals.append(float(json.loads(line)["i"]))
        except (ValueError,KeyError,TypeError): pass
    import matplotlib.pyplot as plt
    plt.plot(vals); plt.ylabel("Ток, А"); plt.xlabel("Замер"); plt.grid(True); plt.show()
if __name__=="__main__": main()
