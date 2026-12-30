import subprocess,sys,time  # 用法：clock_offset.py <user>@<pi>
p=subprocess.Popen(["ssh",sys.argv[1],"python3 -uc 'import time,sys\nfor l in sys.stdin: print(time.time(),flush=True)'"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
r=[]
for _ in range(15):
    a=time.time();p.stdin.write("x\n");p.stdin.flush();t=float(p.stdout.readline());b=time.time();r.append((b-a,t-(a+b)/2))
p.stdin.close(); d,o=min(r); print(f"{o:.3f} rtt {d*1000:.0f}ms")
