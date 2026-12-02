from experiment import *
# Separate analytic checks outside train/test. No dense baseline for large n.
rows=[]
for n in (16,32,64,128):
 for f in ('product','ghz','hybrid'):
  if f=='product':g=[('RX',(q,),math.pi/4) for q in range(n)];o='Z'*n;ref=math.cos(math.pi/4)**n
  elif f=='ghz':g=[('H',(0,),0.)]+[('CX',(q,q+1),0.) for q in range(n-1)];o='X'*n;ref=1.
  else:
   k=n//2;g=[('H',(0,),0.)]+[('CX',(q,q+1),0.) for q in range(k-1)]+[('RY',(q,),math.pi/4) for q in range(k,n)];o='X'*k+'Z'*(n-k);ref=math.cos(math.pi/4)**(n-k)
  v,t=measured(lambda:fixed('hybrid',n,g,o));assert abs(v-ref)<1e-10 and (ref==0 or abs(v/ref-1)<1e-10)
  rows.append(dict(n=n,family=f,expected=ref,value=v,error=abs(v-ref),ms=t,dense_state_bytes=16*2**n))
for n in (1,4,8):
 g=[('H',(q,),0.) for q in range(n)];assert fixed('hybrid',n,g,'I'*n)==1.
# Entangled initial states invalidate factorization: Bell state ZZ=1, each Z=0.
bell=np.array([1,0,0,1])/np.sqrt(2);z=np.diag([1,-1]);assert abs(np.vdot(bell,np.kron(z,z)@bell)-1)<1e-12;assert abs(np.vdot(bell,np.kron(z,np.eye(2))@bell))<1e-12
save('stress.csv',rows);print('12 analytic stress cases and 3 identity cases passed; entangled input counterexample verified.');print(*rows,sep='\n')
