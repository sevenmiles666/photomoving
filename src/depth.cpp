#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using byte = std::uint8_t;
constexpr int max_side=1600;
std::vector<byte> read_exact(const std::filesystem::path& path,std::size_t count) {
    std::ifstream file(path,std::ios::binary);
    if (!file) throw std::runtime_error("cannot read input");
    std::vector<byte> result(count);
    if(!file.read(reinterpret_cast<char*>(result.data()),static_cast<std::streamsize>(count))
       || file.peek()!=std::char_traits<char>::eof())
        throw std::runtime_error("incorrect input byte count");
    return result;
}
template<typename Char> int size_arg(const Char* value){
    const std::basic_string_view<Char> s(value);
    if(s.empty() || s.size()>4) throw std::runtime_error("invalid dimension");
    int n=0;
    for(auto ch:s) {
        if(ch<'0' || ch>'9') throw std::runtime_error("invalid dimension");
        n=n*10+(ch-'0');
    }
    if(n<2 || n>max_side) throw std::runtime_error("dimension outside bounds");
    return n;
}
int quantile(const std::vector<byte>& bytes,double q) {
    std::size_t histogram[256]={};
    for(byte value:bytes) ++histogram[value];
    const auto target=static_cast<std::size_t>((bytes.size()-1)*q);
    std::size_t prefix=0;
    for(int i=0;i<256;++i) if((prefix+=histogram[i])>target) return i;
    return 255;
}
std::vector<byte> illustrative_depth(int w,int h,const std::vector<byte>& rgb){
    // An illustrative composition prior, not monocular depth prediction.
    std::vector<byte> z(static_cast<std::size_t>(w)*h);
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        const auto i=static_cast<std::size_t>(y)*w+x;
        const double down=static_cast<double>(y)/(h-1);
        const double warm=(static_cast<int>(rgb[i*3])-rgb[i*3+2])/255.0;
        z[i]=static_cast<byte>(std::lround(255*std::clamp(.13+.74*down+.07*warm,0.,1.)));
    }
    return z;
}
struct Processed { std::vector<byte> z; double amplitude; };
Processed refine(std::vector<byte> z,const std::vector<byte>& rgb,int w,int h,bool illustrative) {
    const int low=quantile(z,.05), high=quantile(z,.95);
    if(high-low<10) return {std::vector<byte>(z.size(),128),0.0};
    for(auto& value:z) value=static_cast<byte>(std::clamp((static_cast<int>(value)-low)*255/(high-low),0,255));
    std::vector<byte> out(z.size(),0);
    std::size_t steep=0;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x){
        const auto i=static_cast<std::size_t>(y)*w+x;
        if((x+1<w && std::abs(z[i]-z[i+1])>40) || (y+1<h && std::abs(z[i]-z[i+w])>40)) ++steep;
        double sum=0,weight=0;
        for(int dy=-2;dy<=2;++dy) for(int dx=-2;dx<=2;++dx) {
            const int nx=x+dx,ny=y+dy;
            if(nx<0 || nx>=w || ny<0 || ny>=h) continue;
            const auto j=static_cast<std::size_t>(ny)*w+nx;
            const int cd=std::abs(rgb[3*i]-rgb[3*j])+std::abs(rgb[3*i+1]-rgb[3*j+1])+std::abs(rgb[3*i+2]-rgb[3*j+2]);
            const int dd=std::abs(z[i]-z[j]);
            const double a=1.0/(1.0+dx*dx+dy*dy+cd*cd/1250.0+dd*dd/700.0);
            sum+=a*z[j]; weight+=a;
        }
        out[i]=static_cast<byte>(std::lround(sum/weight));
    }
    const double boundary_ratio=static_cast<double>(steep)/z.size();
    const double base=illustrative ? .016 : .027;
    const double amplitude=std::clamp(base/(1.+16.*boundary_ratio),.003,base);
    return {std::move(out),amplitude};
}
}
template<typename Char> int run(int argc,Char** argv){
    try {
        if(argc!=6) throw std::runtime_error("usage: depth WIDTH HEIGHT RGB.raw DEPTH.raw|--demo OUTPUT.raw");
        const int w=size_arg(argv[1]),h=size_arg(argv[2]);
        const auto pixels=static_cast<std::size_t>(w)*h;
        const auto rgb=read_exact(argv[3],pixels*3);
        const bool demo=std::filesystem::path(argv[4])=="--demo";
        auto z=demo ? illustrative_depth(w,h,rgb):read_exact(argv[4],pixels);
        auto result=refine(std::move(z),rgb,w,h,demo);
        std::ofstream f(std::filesystem::path(argv[5]),std::ios::binary|std::ios::trunc);
        if(!f.write(reinterpret_cast<const char*>(result.z.data()),static_cast<std::streamsize>(pixels))
            || !f.flush()) throw std::runtime_error("cannot write output");
        std::cout<<"{\"amplitude\":"<<result.amplitude<<",\"mode\":\""<<(demo?"demo":"model")<<"\"}\n";
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}

#ifdef _WIN32
int wmain(int argc,wchar_t** argv){ return run(argc,argv); }
#else
int main(int argc,char** argv){ return run(argc,argv); }
#endif
