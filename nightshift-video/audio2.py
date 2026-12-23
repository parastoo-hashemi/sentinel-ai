import numpy as np,sys,wave
from scipy.signal import butter,sosfilt
vo,out=sys.argv[1:];SR=48000;N=int(SR*28.5);rng=np.random.default_rng(3)
mus=np.zeros((N,2));fx=np.zeros((N,2));vx=np.zeros((N,2))
def add(b,s,t,g=1,pan=0):
    i=int(t*SR);s=s[:max(0,N-i)];b[i:i+len(s),0]+=s*g*(1-max(0,pan));b[i:i+len(s),1]+=s*g*(1+min(0,pan))
T=lambda d:np.arange(int(d*SR))/SR
f=lambda x,lo=None,hi=None:sosfilt(butter(2,[lo,hi] if lo and hi else (lo or hi),'bandpass' if lo and hi else ('highpass' if lo else 'lowpass'),fs=SR,output='sos'),x)
def env(n,a,r):
    e=np.ones(n);a=int(a*SR);r=int(r*SR);e[:a]=np.linspace(0,1,a)**2;e[-r:]*=np.linspace(1,0,r)**1.5;return e
def pad(notes,d,hi=900,a=.6,r=.8):
    t=T(d);L=np.zeros((len(t),2))
    for n in notes:
        for c in range(2):
            for det in(-.004,.0015,.005):
                w=n*(1+det*(1 if c else -1));L[:,c]+=sum(np.sin(2*np.pi*w*h*t+rng.random()*6)/h**1.4 for h in range(1,7))
    L=np.stack([f(L[:,0],hi=hi),f(L[:,1],hi=hi)],1)/len(notes)/3;return L*env(len(t),a,r)[:,None]
def addst(b,s,t,g):i=int(t*SR);s=s[:N-i];b[i:i+len(s)]+=s*g
def kick(g=1):t=T(.5);return np.sin(2*np.pi*(46*t+9*(1-np.exp(-t*28))))*np.exp(-t*8)*g
def boom():t=T(2.6);return (np.sin(2*np.pi*(34*t+14*(1-np.exp(-t*9))))+.35*np.sin(2*np.pi*68*t))*np.exp(-t*1.7)*np.minimum(1,t*300)
def bell(fr,d=1.2):t=T(d);return sum(np.sin(2*np.pi*fr*k*t)*np.exp(-t*(3.2+k*1.6))/k**1.3 for k in(1,2,3.01))*np.minimum(1,t*400)

t=T(7.5);add(mus,(np.sin(2*np.pi*55*t)+.4*np.sin(2*np.pi*110.3*t))*np.minimum(1,t/1.2)*np.minimum(1,(7.5-t)/.5),0,.1)
for k,(c,s,d) in enumerate([([110,164.8,220,261.6],0,3.9),([87.3,174.6,220,261.6],3.8,3.8),([73.4,146.8,220,293.7],7.5,2.8),([58.3,116.5,233.1,293.7],10.2,2.8),([65.4,130.8,196,329.6],12.9,2.7)]):
    addst(mus,pad(c,d,1200,.3,.4),s,.6)
for i in range(23):
    s=3.8+i*.5;add(mus,kick(),s,.3);add(mus,bell([440,523,659,784][i%4],.5),s+.25,.05,(-1)**i*.5)
    h=f(rng.standard_normal(int(.06*SR)),7000)*np.exp(-T(.06)*70);add(mus,h,s+.25,.06)
for s in(4.2,4.6,5):add(fx,bell(587,.6),s,.08)
for s,fr in((8.2,392),(9.6,440),(10.9,523)):add(fx,bell(fr,.7),s,.11)
for i in range(8):add(fx,bell([523,587,659,698,784,880,988,1047][i],.8),11.65+i*.17,.09,(-1)**i*.3)
for i in range(2):add(fx,bell(330-i*19,.8),13.1+i*.14,.15)
addst(mus,pad([55,82.4,110,130.8],6.5,600,.2,.5),15.5,.55)
for k in range(2):
    for i,fr in enumerate((880,1108.7,1318.5)):add(fx,bell(fr,.9),17.55+k*.42+i*.085,.07)
for i in range(8):add(mus,kick(),17.5+i*.5,.22)
addst(mus,pad([87.3,130.8,174.6,220,261.6],3.4,2000,.35,.5),21.8,.85);addst(mus,pad([65.4,130.8,196,261.6,329.6],3.7,2200,.4,1.6),24.8,.95)
for i,fr in enumerate((349.2,440,523.3,698.5,880,698.5,523.3,440,523.3)):add(mus,bell(fr,1.6),21.9+i*.33,.09,(-1)**i*.4)
add(mus,boom(),25,.4)
# voice
duck=np.ones(N)
for i,s in((0,.4),(1,4),(2,7.75),(3,15.7),(4,22.05),(5,24.4)):
    w=wave.open(f'{vo}/{i}.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16)/32768;assert w.getframerate()==SR
    a=f(a,85);a=np.tanh(a/np.abs(a).max()*1.5)*.62;add(vx,a,s);print(i,s,round(s+len(a)/SR,2));duck[int(s*SR):int((s+len(a)/SR)*SR)]=.5
k=int(.15*SR);duck=np.convolve(duck,np.ones(k)/k,'same')[:,None]
def room(x,g):
    y=x.copy()
    for d,q in((.031,.5),(.047,.4),(.071,.3),(.113,.2),(.171,.12)):
        n=int(d*SR);y[n:]+=x[:-n][:,::-1]*q*g
    return y
m=room(mus,.8)*duck*.8+room(fx,.8)*(.35+.65*duck)+room(vx,.12)*1.0
m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR))[:,None]
m=np.tanh(m*1.15);m*=.89/np.abs(m).max();print('rms',[round(float(20*np.log10(np.sqrt((m[a*SR:b*SR]**2).mean())+1e-9)),1) for a,b in((0,4),(4,7),(8,13),(16,21),(22,24),(25,28))])
w=wave.open(out,'w');w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((m*32767).astype(np.int16).tobytes())
