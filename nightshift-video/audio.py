import numpy as np,sys,wave
from scipy.signal import butter,sosfilt
vo,out=sys.argv[1:];SR=48000;N=SR*30;rng=np.random.default_rng(3)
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
# 0-7 hum and tension
t=T(7);hum=(np.sin(2*np.pi*55*t)+.5*np.sin(2*np.pi*110.3*t)+.25*np.sin(2*np.pi*164.8*t))*np.minimum(1,t/1.2);add(mus,hum*np.where(t>6.96,(7-t)/.04,1),0,.13)
addst(mus,pad([110,164.8,220],3.4,700,1.2,.5),0,.5);addst(mus,pad([110,116.5,174.6,233.1],4,1100,.6,.04),3,.55)
for i in range(7):add(fx,bell([440,554,659,880][i%4],.9),.4+i*.3,.07,(-1)**i*.5)
for i in range(8):add(mus,kick(),3+i*.5,.28+.03*i)
x=3.95+.25
while x<6.93:
    p=(x-4.2)/2.75;fr=rng.choice([880,988,1175,1319]);q=T(.085);add(fx,np.sign(np.sin(2*np.pi*fr*q))*.5*env(len(q),.004,.02)+np.sin(2*np.pi*fr*q)*env(len(q),.004,.02),x,.03+.09*p,rng.uniform(-.7,.7));x+=.3-.23*p
# 7 silence, 7.35 drop
add(mus,boom(),7.35,.75);addst(mus,pad([73.4,110,146.8,220],2.9,900,.3,.4),7.35,.75)
n=f(rng.standard_normal(int(1.6*SR)),400,3500)*env(int(1.6*SR),.5,1);add(fx,n,7.35,.06)
# 10-20 beat, 120 bpm
for k,(c,s) in enumerate([([73.4,146.8,220,293.7],10),([58.3,116.5,233.1,349.2],12.5),([87.3,174.6,220,261.6],15),([65.4,130.8,196,329.6],17.5)]):
    addst(mus,pad(c,2.7,1300,.15,.35),s,.6)
    for j in range(10):
        q=T(.24);add(mus,f(np.sign(np.sin(2*np.pi*c[0]*q)),hi=420)*np.exp(-q*9),s+j*.25,.2)
        add(mus,bell(c[1+j%3]*2,.5),s+j*.25,.05,(-1)**j*.5)
for i in range(20):
    s=10+i*.5;add(mus,kick(),s,.46);h=f(rng.standard_normal(int(.06*SR)),7000)*np.exp(-T(.06)*70);add(mus,h,s+.25,.09)
    if i%2 and i>3:add(mus,f(rng.standard_normal(int(.16*SR)),1200,6000)*np.exp(-T(.16)*28),s,.16)
for i in range(22):add(fx,f(rng.standard_normal(int(.02*SR)),2500)*np.exp(-T(.02)*250),11.3+i*.037,.13,rng.uniform(-.6,.6))
add(fx,bell(587,1.2),13.3,.16)
for s,fr in((15.5,392),(16.5,523)):add(fx,bell(fr,.6),s,.11)
for i,fr in enumerate((523.3,659.3,784,1046.5)):add(fx,bell(fr,1.4),18.5+i*.07,.13)
# 20-24
addst(mus,pad([55,82.4,110],4.1,380,.2,.4),20,.5);add(fx,bell(330,.7),21,.14);add(fx,bell(311,.7),21.12,.12)
for k in range(2):
    for i,fr in enumerate((1046.5,1318.5,1568)):add(fx,bell(fr,.9),22.5+k*.42+i*.085,.17)
q=T(.7);add(fx,np.sin(2*np.pi*150*q)*env(len(q),.02,.05),22.5,.05)
# 24-30 warm
addst(mus,pad([87.3,130.8,174.6,220,261.6],3.3,2000,.35,.5),24,.85);addst(mus,pad([65.4,130.8,196,261.6,329.6],3,2200,.3,1.9),27,.95)
for i,fr in enumerate((349.2,440,523.3,698.5,880,698.5,523.3,440,523.3)):add(mus,bell(fr,1.6),24.1+i*.33,.1,(-1)**i*.4)
add(mus,boom(),28.4,.4)
for fr in(261.6,523.3,784):add(fx,bell(fr,1.6),28.4,.1)
# voice
duck=np.ones(N)
for i,s in((0,.5),(1,3.35),(2,7.8),(3,10.4),(4,15.5),(5,20.55),(6,24.2),(8,27.5)):
    w=wave.open(f'{vo}/{i}.wav');a=np.frombuffer(w.readframes(w.getnframes()),np.int16)/32768;assert w.getframerate()==SR
    a=f(a,85);a=np.tanh(a/np.abs(a).max()*1.5)*.62;add(vx,a,s);print(i,s,round(s+len(a)/SR,2));duck[int(s*SR):int((s+len(a)/SR)*SR)]=.5
k=int(.15*SR);duck=np.convolve(duck,np.ones(k)/k,'same')[:,None]
def room(x,g):
    y=x.copy()
    for d,q in((.031,.5),(.047,.4),(.071,.3),(.113,.2),(.171,.12)):
        n=int(d*SR);y[n:]+=x[:-n][:,::-1]*q*g
    return y
m=room(mus,.8)*duck*.8+room(fx,.8)*(.35+.65*duck)+room(vx,.12)*1.0
m[int(7.0*SR):int(7.33*SR)]*=.0 ;m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR))[:,None]
m=np.tanh(m*1.15);m*=.89/np.abs(m).max();print('rms',[round(float(20*np.log10(np.sqrt((m[a*SR:b*SR]**2).mean())+1e-9)),1) for a,b in((0,3),(3,7),(7,10),(10,15),(15,20),(20,24),(24,27),(27,30))])
w=wave.open(out,'w');w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((m*32767).astype(np.int16).tobytes())
