// Two surface layers, full-stack vias. Clearance by rasterizing the exact width of
// each other net around rectangles, circles and capsules. Native KiCad DRC is final.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <map>
#include <numeric>
#include <queue>
#include <random>
#include <string>
#include <tuple>
#include <utility>
#include <vector>
using namespace std;
using D=double;
static int W,H,M,vcost,variant,rounds;
static D maxx,maxy,grid,gridinv;
static D gap=.20, via=.30;
struct P {string r;D x,y;int l;D w,h;};
struct G {int tied=0;vector<P> pads; vector<int> anchors;};
struct S {
    char k='P';string n;int l=0;D x{},y{},u{},v{},r{};
};
struct Net {
    string n;int plane=0;D w=.2;int rank=0;vector<G> g;
    vector<S> result;vector<string> miss;D length=0;int vias=0;D span=0;
};
static vector<S> fixed_obstacles;
static vector<Net> nets;
static inline int X(int i){return i%W;}
static inline int Y(int i){return (i%M)/W;}
static inline int L(int i){return i/M;}
static inline int ix(int x,int y,int l){return x+y*W+l*M;}
static inline int flip(int i){return (i>=M)?i-M:i+M;}
static inline D sq(D x){return x*x;}
static inline D bound(D x,D a,D b){return max(a,min(b,x));}
static vector<unsigned char> blocked,novia,soft,goal;
static vector<unsigned short> history;
static vector<unsigned char> trace_use,via_use;
static bool negotiate=false,temporary=false;
static int present=0,weight=10;
static vector<int> dis,back;
static vector<signed char> orient;
static int dir[8];
static void paint(const S &a,const Net &n){
    bool same=(a.n==n.n);
    bool ispad=(a.k=='P'||a.k=='C'),isvia=(a.k=='V');
    if(same&&!ispad&&!isvia)return;
    D x0=a.x,x1=a.x,y0=a.y,y1=a.y;
    if(a.k=='P'){x0-=a.u;x1+=a.u;y0-=a.v;y1+=a.v;}
    if(a.k=='L'){x0=min(x0,a.u);x1=max(x1,a.u);y0=min(y0,a.v);y1=max(y1,a.v);}
    // 10 um extra for diagonal sampling around corners. Orthogonal pitch may touch the nominal .20 limit.
    D rw=a.r+gap+n.w*.5;
    D rv=a.r+via+(same?(ispad?.105:.095):gap);
    if(isvia)rv=max(rv,a.r+via+.10);
    D ds=max(rw+.26,rv+.03);
    int lo=max(0,int((x0-ds)*gridinv)),hi=min(W-1,int((x1+ds)*gridinv)+1);
    int up=max(0,int((y0-ds)*gridinv)),dn=min(H-1,int((y1+ds)*gridinv)+1);
    D dx=a.u-a.x,dy=a.v-a.y,iv=1./max(1e-10,dx*dx+dy*dy);
    for(int y=up;y<=dn;y++){
        for(int x=lo,i=y*W+lo;x<=hi;x++,i++){
            D xx=x*grid-a.x,yy=y*grid-a.y,z=0;
            if(a.k=='P')z=sq(max(0.,abs(xx)-a.u))+sq(max(0.,abs(yy)-a.v));
            else if(a.k=='L'){
                D t=bound((xx*dx+yy*dy)*iv,0.,1.);
                z=sq(xx-t*dx)+sq(yy-t*dy);
            }else z=xx*xx+yy*yy;
            if(z<rv*rv-1e-9){
                if(temporary)via_use[i]=1;else novia[i]=1;
            }
            if(same)continue;
            bool hit=z<rw*rw-1e-9;
            // Prevent chords cutting a curved corner where clearance is tight.
            if(!hit&&z<sq(rw+.010)&&z>sq(rw)+1e-9)hit=true;
            bool near=z<sq(rw+.15);
            for(int j=(a.l==1?1:0);j<=(a.l==0?0:1);j++){
                int pt=i+j*M;
                if(hit){if(temporary)trace_use[pt]=1;else blocked[pt]=1;}
                if(near)soft[pt]=2;
            }
        }
    }
}
static void borders(Net &n){
    fill(blocked.begin(),blocked.end(),0);
    fill(novia.begin(),novia.end(),0);
    fill(soft.begin(),soft.end(),0);
    if(negotiate){
        fill(via_use.begin(),via_use.end(),0);
        fill(trace_use.begin(),trace_use.end(),0);
    }
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        D d=min({x*grid,y*grid,maxx-x*grid,maxy-y*grid});
        if(d<.55+.5*n.w)blocked[ix(x,y,0)]=blocked[ix(x,y,1)]=1;
        if(d<.55+via)novia[ix(x,y,0)]=1;
    }
}
static void anchors(G &g){
    g.anchors.clear();
    for(const auto &a:g.pads){
        int cx=lround(a.x*gridinv),cy=lround(a.y*gridinv);
        int dx=max(0,int((a.w-.12)*gridinv)),dy=max(0,int((a.h-.12)*gridinv));
        // Trace termination on a pad's axes. Prefer an escape in line with a gull-wing lead.
        for(int l=0;l<2;l++)if(a.l==l||a.l==2){
            for(int d=-dx;d<=dx;d++){
                int i=ix(cx+d,cy,l);if(!blocked[i])g.anchors.push_back(i);
            }
            for(int d=-dy;d<=dy;d++)if(d){
                int i=ix(cx,cy+d,l);if(!blocked[i])g.anchors.push_back(i);
            }
        }
    }
}
static void emit(Net &n, int a,int b){
    if(a==b)return;
    S s;s.n=n.n;s.l=L(a);s.x=grid*X(a);s.y=grid*Y(a);
    if(L(a)!=L(b)){
        s.k='V';s.l=2;s.r=via;n.vias++;
        if(a!=flip(b))abort();
        paint(s,n);
    }else{
        s.k='L';s.r=n.w*.5;s.u=grid*X(b);s.v=grid*Y(b);
        n.length+=hypot(s.u-s.x,s.v-s.y);
    }
    n.result.push_back(s);
}
static vector<int> connect(Net &n,const vector<int>&src,const vector<int>&dest,bool local){
    const int inf=999999999;
    if(src.empty()||(!local&&dest.empty()))return {};
    int xmin=W,xmax=0,ymin=H,ymax=0,m=0;
    for(int i:dest){
        goal[i]=1;xmin=min(xmin,X(i));ymin=min(ymin,Y(i));
        xmax=max(xmax,X(i));ymax=max(ymax,Y(i));m|=(1<<L(i));
    }
    auto heur=[&](int i){
        if(local)return 0;
        int x=X(i),y=Y(i);
        int a=max({0,xmin-x,x-xmax}),b=max({0,ymin-y,y-ymax});
        return (10*max(a,b)+4*min(a,b))*weight/10+((m&(1<<L(i)))?0:vcost*10);
    };
    using A=array<int,3>;
    priority_queue<A,vector<A>,greater<A>> fringe;
    static vector<int> touched;
    touched.clear();
    for(int i:src)if(!blocked[i]&&dis[i]>0){
        back[i]=-1;orient[i]=-1;dis[i]=0;touched.push_back(i);fringe.push({heur(i),0,i});
    }
    int end=-1,val=inf;
    while(!fringe.empty()){
        auto [est,neg,i]=fringe.top();fringe.pop();int d=-neg;
        if(est>=val)break;
        if(d!=dis[i])continue;
        if(goal[i]){end=i;val=d;break;}
        int vc=100;
        if(local&&negotiate)vc+=present*8*via_use[i%M]+(history[i]+history[flip(i)])*2;
        if(local&&(!novia[i%M])&&(d+vc<val)){
            end=i;val=d+vc;
        }
        if(local&&d>(negotiate?12000:800))break;
        for(int k=0;k<=(local?7:8);k++){
            if(k==8&&(novia[i%M]||orient[i]==8))continue;
            int a=k==8?flip(i):i+dir[k];
            if(blocked[a])continue;
            int cost=k==8?vcost*10:(k&1?14:10)+soft[a];
            if(negotiate){
                if(k==8)cost+=present*8*via_use[i%M]+(history[i]+history[a])*2;
                else cost+=present*trace_use[a]+history[a];
            }
            int old=orient[i];
            if(k!=8&&old>=0&&old<8&&old!=k){
                int turn=abs(k-old);turn=min(turn,8-turn);
                if(turn>=3)continue;
                cost+=turn==1?32:80;
            }
            int g=d+cost;
            if(dis[a]<=g)continue;
            if(dis[a]==inf)touched.push_back(a);
            dis[a]=g;back[a]=i;orient[a]=k;
            fringe.push({g+heur(a),-g,a});
        }
    }
    bool usevia=local&&end>=0&&!goal[end];
    for(int i:dest)goal[i]=0;
    for(int i:touched)dis[i]=inf;
    vector<int> cells;
    if(end<0)return cells;
    // Backtrack and collapse collinear runs. Reserve the through hole on both layers.
    if(usevia){emit(n,end,flip(end));cells.push_back(flip(end));}
    int a=end,prev=-2;
    for(int i=end;i>=0;i=back[i]){
        cells.push_back(i);
        if(prev!=-2&&orient[i]!=prev){emit(n,a,i);a=i;}
        prev=orient[i];
    }
    return cells;
}
static void solve(Net &n){
    n.result.clear();n.miss.clear();n.length=0;n.vias=0;
    borders(n);
    for(const S &a:fixed_obstacles)paint(a,n);
    temporary=negotiate;
    for(const Net &o:nets)if(&o!=&n)for(const S &a:o.result)paint(a,n);
    temporary=false;
    for(auto &g:n.g)anchors(g);
    vector<int> tree;
    if(n.plane){
        for(auto &g:n.g)if(g.tied)tree.insert(tree.end(),g.anchors.begin(),g.anchors.end());
        for(auto &g:n.g)if(!g.tied){
            auto z=connect(n,g.anchors,tree,true);
            if(z.empty())n.miss.push_back(g.pads[0].r);
            else{
                tree.insert(tree.end(),z.begin(),z.end());
                tree.insert(tree.end(),g.anchors.begin(),g.anchors.end());
            }
        }
        return;
    }
    int nt=int(n.g.size());
    vector<int>used(nt,0);
    int seed=0;
    if(variant)seed=(variant+int(n.n.size()))%nt;
    used[seed]=1;tree=n.g[seed].anchors;
    for(int q=1;q<nt;q++){
        D best=1e30;int j=-1;
        for(int k=0;k<nt;k++)if(!used[k]){
            if(j<0)j=k;
            for(auto &pad:n.g[k].pads)for(int i:tree){
                D a=sq(X(i)*grid-pad.x)+sq(Y(i)*grid-pad.y)+(pad.l!=2&&pad.l!=L(i)?.5:0.);
                if(a<best){best=a;j=k;}
            }
        }
        auto &g=n.g[j];used[j]=1;
        auto z=connect(n,g.anchors,tree,false);
        if(z.empty())n.miss.push_back(g.pads[0].r);
        else{
            tree.insert(tree.end(),z.begin(),z.end());tree.insert(tree.end(),g.anchors.begin(),g.anchors.end());
        }
    }
}

// Negotiated congestion for the dense controller boards. Only provisional
// routes may move. Pads, mechanical holes, manually defined copper and
// forbidden regions remain hard obstacles in every pass.
struct Capsule {
    D x,y,u,v,r,dx,dy,inv,x0,x1,y0,y1;
    int l,owner;
    Capsule(const S &s,int k) {
        x=s.x;y=s.y;u=s.k=='V'?s.x:s.u;v=s.k=='V'?s.y:s.v;r=s.r;l=s.l;owner=k;
        x0=min(x,u)-r;x1=max(x,u)+r;y0=min(y,v)-r;y1=max(y,v)+r;
        dx=u-x;dy=v-y;inv=1./max(1e-10,dx*dx+dy*dy);
    }
};

static D conflict(const Capsule &a,const Capsule &b,D &xx,D &yy) {
    D best=1e10;
    auto test=[&](D x,D y,const Capsule &c){
        D t=bound(((x-c.x)*c.dx+(y-c.y)*c.dy)*c.inv,0.,1.);
        D u=c.x+t*c.dx,v=c.y+t*c.dy;
        D d=sq(u-x)+sq(v-y);
        if(d<best){best=d;xx=(u+x)*.5;yy=(v+y)*.5;}
    };
    test(a.x,a.y,b);test(a.u,a.v,b);test(b.x,b.y,a);test(b.u,b.v,a);
    D det=a.dx*b.dy-a.dy*b.dx;
    if(abs(det)>1e-10) {
        D t=((b.x-a.x)*b.dy-(b.y-a.y)*b.dx)/det;
        D k=((b.x-a.x)*a.dy-(b.y-a.y)*a.dx)/det;
        if(t>=0&&t<=1&&k>=0&&k<=1){xx=a.x+t*a.dx;yy=a.y+t*a.dy;best=0;}
    }
    return best;
}

static int evaluate(vector<int> &cost,int increment){
    vector<Capsule> sweep;
    for(size_t i=0;i<nets.size();i++)for(const S &s:nets[i].result)sweep.emplace_back(s,i);
    sort(sweep.begin(),sweep.end(),[](const auto &a,const auto &b){return a.x0<b.x0;});
    fill(cost.begin(),cost.end(),0);
    int found=0;
    for(size_t i=0;i<sweep.size();i++){
        const auto &a=sweep[i];
        for(size_t j=i+1;j<sweep.size();j++){
            const auto &b=sweep[j];
            if(b.x0>a.x1+gap)break;
            if(a.owner==b.owner||a.y0>b.y1+gap||b.y0>a.y1+gap)continue;
            if(a.l!=2&&b.l!=2&&a.l!=b.l)continue;
            D xx=0,yy=0;
            if(conflict(a,b,xx,yy)>=sq(a.r+b.r+gap)-1e-9)continue;
            cost[a.owner]++;cost[b.owner]++;found++;
            if(increment<0)cerr<<"pair "<<nets[a.owner].n<<" "<<nets[b.owner].n<<" at "<<xx<<" "<<yy<<" layer "<<min(a.l,b.l)<<"\n";
            if(increment<=0)continue;
            int x=lround(xx*gridinv),y=lround(yy*gridinv);
            int len=(a.l==2||b.l==2)?5:4;
            for(int l=0;l<2;l++){
                if((a.l!=2&&a.l!=l)||(b.l!=2&&b.l!=l))continue;
                for(int dy=-len;dy<=len;dy++)for(int dx=-len;dx<=len;dx++){
                    if(x+dx<0||y+dy<0||x+dx>=W||y+dy>=H)continue;
                    int ii=ix(x+dx,y+dy,l);
                    int d=dx*dx+dy*dy;
                    if(d<=len*len)history[ii]=min(2400,history[ii]+max(1,increment*(len*len-d)/(len*len)));
                }
            }
        }
    }
    return found;
}

static vector<Net> negotiate_all(vector<int> order){
    history.resize(2*M);trace_use.resize(2*M);via_use.resize(M);
    mt19937 rng(32617+variant);
    vector<int> cost(nets.size(),1);
    vector<Net> best;
    int bestval=1e9;
    const int initvariant=variant;
    negotiate=true;
    for(int round=0;round<rounds;round++){
        present=min(450,18+round*8);
        weight=round<10?17:14;
        if(round>0){
            shuffle(order.begin(),order.end(),rng);
            stable_sort(order.begin(),order.end(),[&](int a,int b){return cost[a]>cost[b];});
        }
        int active=0;
        for(int i:order)if(cost[i]||!nets[i].miss.empty()){
            variant=initvariant+(round/12);
            solve(nets[i]);active++;
        }
        int col=evaluate(cost,min(65,9+round*2)),miss=0,nv=0;
        D length=0;
        for(auto &n:nets){miss+=n.miss.size();nv+=n.vias;length+=n.length;}
        cerr<<"negotiation "<<round<<" nets "<<active<<" conflicts "<<col<<" missing "<<miss<<" vias "<<nv<<" mm "<<lround(length);
        if(miss||col<12)for(int i:order)if(!nets[i].miss.empty()||(col<12&&cost[i]))cerr<<" "<<nets[i].n;
        cerr<<'\n';
        int score=col+1000*miss;
        if(score<bestval){bestval=score;best=nets;}
        if(!score)break;
        if(round%8==7)for(auto &v:history)v=v*94/100;
    }
    nets=best;
    if(bestval>0){
        cerr<<"INCOMPLETE negotiation, score "<<bestval<<'\n';
        evaluate(cost,-1);
        exit(6);
    }
    // Revisit long detours with all other nets hard constrained. Only
    // accept a fully connected route when its weighted cost decreases.
    negotiate=false;
    weight=11;
    auto score=[](const Net &n){
        return n.length+n.vias*4.8+n.result.size()*.35;
    };
    for(int k=0;k<2;k++){
        int moves=0;
        variant=initvariant+k;
        stable_sort(order.begin(),order.end(),[&](int i,int j){return score(nets[i])>score(nets[j]);});
        for(int i:order){
            if(nets[i].plane)continue;
            Net old=nets[i];
            solve(nets[i]);
            if(!nets[i].miss.empty()||score(nets[i])+.01>=score(old))nets[i]=move(old);
            else moves++;
        }
        int clash=evaluate(cost,0);
        cerr<<"refine "<<k<<" replaced "<<moves<<" conflicts "<<clash<<'\n';
        if(clash){nets=best;break;}
        best=nets;
    }
    return best;
}

int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    if(!(cin>>maxx>>maxy>>grid>>vcost>>variant>>rounds>>gap>>via))return 3;
    if(gap < .155 || via < .275 || grid < .05 || grid > .1)return 3;
    gridinv=1./grid;W=lround(maxx*gridinv)+1;H=lround(maxy*gridinv)+1;M=W*H;
    int dx[]={1,1,0,-1,-1,-1,0,1},dy[]={0,1,1,1,0,-1,-1,-1};
    for(int j=0;j<8;j++)dir[j]=dx[j]+W*dy[j];
    blocked.resize(2*M);soft.resize(2*M);novia.resize(M);goal.resize(2*M);
    dis.assign(2*M,999999999);back.resize(2*M);orient.resize(2*M);
    char k;
    while(cin>>k&&k!='E'){
        if(k=='N'){
            Net n;int ng;cin>>n.n>>n.plane>>n.w>>n.rank>>ng;
            D lx=maxx,ly=maxy,hx=0,hy=0;
            n.g.resize(ng);
            for(G &g:n.g){
                int np;cin>>g.tied>>np;g.pads.resize(np);
                for(P &t:g.pads){
                    cin>>t.r>>t.x>>t.y>>t.l>>t.w>>t.h;
                    lx=min(lx,t.x);hx=max(hx,t.x);ly=min(ly,t.y);hy=max(hy,t.y);
                }
            }
            n.span=hx-lx+hy-ly;nets.push_back(n);
        }else{
            S a;a.k=k;
            cin>>a.n>>a.l>>a.x>>a.y;
            if(k=='P'||k=='L')cin>>a.u>>a.v;
            if(k!='P')cin>>a.r;
            fixed_obstacles.push_back(a);
        }
        if(!cin){cerr<<"Invalid input: "<<k<<'\n';return 4;}
    }
    if(k!='E')return 5;
    vector<int> order(nets.size());iota(order.begin(),order.end(),0);
    auto pr=[&](int i){auto &n=nets[i];return n.plane?-5000.:(n.rank?(-3000.+n.rank):n.span);};
    stable_sort(order.begin(),order.end(),[&](int a,int b){return pr(a)<pr(b);});
    mt19937 gen(5432+variant);
    vector<Net> best;
    D bestscore=1e99;
    if(rounds>=10)best=negotiate_all(order);
    else for(int round=0;round<rounds;round++){
        for(auto &n:nets)n.result.clear();
        for(int i:order)solve(nets[i]);
        int miss=0,nv=0;D len=0;
        for(auto &n:nets){miss+=n.miss.size();nv+=n.vias;len+=n.length;}
        D score=miss*1e6+nv*5+len;
        if(score<bestscore){best=nets;bestscore=score;}
        cerr<<"route "<<round<<" length "<<len<<" vias "<<nv<<" failed "<<miss<<" ";
        for(auto &n:nets)if(!n.miss.empty())cerr<<n.n<<' ';
        cerr<<'\n';
        if(!miss)break;
        map<int,D> v;
        for(int i:order)v[i]=nets[i].plane?-5000.:nets[i].miss.empty()?pr(i)+D(gen()%20)*.3:-4500.;
        stable_sort(order.begin(),order.end(),[&](int a,int b){return v[a]<v[b];});
        variant++;
    }
    cout.precision(10);
    for(Net &n:best){
        for(const string &m:n.miss)cout<<"X "<<n.n<<' '<<m<<'\n';
        for(auto &a:n.result){
            if(a.k=='V')cout<<"V "<<n.n<<' '<<a.x<<' '<<a.y<<' '<<2*a.r<<'\n';
            else cout<<"L "<<n.n<<' '<<a.l<<' '<<2*a.r<<' '<<a.x<<' '<<a.y<<' '<<a.u<<' '<<a.v<<'\n';
        }
    }
}
