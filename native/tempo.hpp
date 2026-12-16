#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

// Waveform similarity overlap-add. The analysis position stays on the source clock.
// Both channels use the same alignment to keep the stereo image intact.
struct Tempo {
    int channels,hop,overlap,radius;
    long long begin=0,written=0,total=0;
    std::vector<short> input,tail,output;

    Tempo(int hz,int ch):channels(ch),hop(hz*30/1000),overlap(hz/100),radius(hz*7/1000),
        tail(overlap*ch),output(hop*ch) {}

    void reset(double frames,float rate) {
        input.clear();
        begin=written=0;
        total=std::llround(frames/rate);
    }

    int align(int center) const {
        int best=center;
        double score=-1e9;
        // A sparse correlation search followed by sample-accurate alignment.
        auto search=[&](int lo,int hi,int step){
            for(int offset=lo;offset<=hi;offset+=step) {
                double xy=0,energy=1;
                auto p=input.data()+offset*channels;
                for(int i=0;i<overlap*channels;i+=step*channels) {
                    for(int c=0;c<channels;c++) {
                        double x=p[i+c];
                        xy+=x*tail[i+c];energy+=x*x;
                    }
                }
                double value=xy/std::sqrt(energy);
                if(value>score || (value==score && std::abs(offset-center)<std::abs(best-center))){
                    score=value;best=offset;
                }
            }
        };
        int lo=std::max(0,center-radius),hi=center+radius;
        search(lo,hi,4);
        score=-1e9;
        search(std::max(lo,best-4),std::min(hi,best+4),1);
        return best;
    }

    template<class Read>
    int next(float rate,Read read) {
        int frames=int(std::min<long long>(hop,total-written));
        if(!frames)return 0;
        long long ideal=std::llround(written*double(rate));
        int drop=int(std::min<long long>(input.size()/channels,std::max(0LL,ideal-radius-begin)));
        input.erase(input.begin(),input.begin()+drop*channels);
        begin+=drop;
        int center=int(ideal-begin);
        int needed=(center+radius+hop+overlap)*channels;
        int have=int(input.size());
        if(have<needed) {
            input.resize(needed);
            if(!read(input.data()+have,needed-have))return -1;
        }
        bool blend=written && rate!=1;
        auto source=input.data()+(blend?align(center):center)*channels;
        std::copy_n(source,frames*channels,output.data());
        if(blend) {
            for(int i=0;i<std::min(overlap,frames);i++) {
                for(int c=0;c<channels;c++) {
                    int j=i*channels+c;
                    output[j]=short((int(tail[j])*(overlap-i)+int(source[j])*i)/overlap);
                }
            }
        }
        std::copy_n(source+frames*channels,tail.size(),tail.data());
        written+=frames;
        return frames*channels;
    }
};
