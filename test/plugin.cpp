#define PACKAGE_VERSION "0.5.0"
#include "common.hpp"
#include "output.hpp"
#include <utility>
#include <chrono>
#include <cstdint>
struct Location {string file; int line=0;};
struct Case {string label,reason; Location location;};
static thread_local vector<Case> results;
static thread_local Location nextLocation;
static Value locate(int,Args a){
    nextLocation={};
    Location loc{str(a[0]),integer(a[1],1)};
    check(!loc.file.empty(),"ファイル名が必要です");
    nextLocation=std::move(loc);
    return hajimu_bool(true);
}
static string quoteText(const string& s){
    ostringstream out;
    out<<quoted(s);
    return out.str();
}
static string describe(const Value& x){
    switch(x.type){
        case VALUE_ARRAY: return "配列("+to_string(len(x))+")";
        case VALUE_DICT: return "辞書("+to_string(x.dict.length)+")";
        case VALUE_STRING: return quoteText(str(x));
        case VALUE_NULL: return "null";
        case VALUE_NUMBER: case VALUE_BOOL: return scalar(x);
        default: throw runtime_error("比較対象は基本型・配列・辞書に限ります");
    }
}
// 差がある場合だけ、最初に異なる要素までの経路を組み立てる。
static string difference(const Value& x,const Value& y,int depth=0){
    check(depth<64,"比較対象が深すぎます");
    if(x.type==y.type){
        if(x.type==VALUE_ARRAY && len(x)==len(y)){
            for(int i=0;i<len(x);i++){
                auto diff=difference(at(x,i),at(y,i),depth+1);
                if(!diff.empty()) return "["+to_string(i)+"]"+diff;
            }
            return "";
        }
        if(x.type==VALUE_DICT){
            map<string,int> actual;
            for(int i=0;i<x.dict.length;i++) actual.emplace(x.dict.keys[i],i);
            for(int i=0;i<y.dict.length;i++){
                auto it=actual.find(y.dict.keys[i]);
                if(it==actual.end()) return "["+quoteText(y.dict.keys[i])+"] キーがありません";
                auto diff=difference(x.dict.values[it->second],y.dict.values[i],depth+1);
                if(!diff.empty()) return "["+quoteText(it->first)+"]"+diff;
                actual.erase(it);
            }
            return actual.empty()?"":"["+quoteText(actual.begin()->first)+"] 余分なキーです";
        }
        if(x.type!=VALUE_ARRAY && (x.type==VALUE_NUMBER ? num(x)==num(y) : describe(x)==describe(y))) return "";
    }
    return " 実測: "+describe(x)+" 期待: "+describe(y);
}
enum Mode {Equal, Different, Near, Close, Truth, Falsehood};
template<Mode mode> static Value expect(int,Args a){
    auto location=std::exchange(nextLocation,Location{});
    Case item{str(a[0]),"",std::move(location)};
    try {
        if(mode==Near || mode==Close){
            double delta=num(a[3]),rel=mode==Close?num(a[4]):0;
            check(delta>=0 && rel>=0 && rel<1,"絶対許容差は0以上、相対許容差は0以上1未満です");
            double x=num(a[1]),y=num(a[2]);
            if(abs(x-y)>max(delta,rel*max(abs(x),abs(y)))){
                item.reason="実測: "+describe(a[1])+" 期待: "+describe(a[2])+" 許容差: "+scalar(a[3]);
                if(mode==Close) item.reason+=" 相対許容差: "+scalar(a[4]);
            }
        } else if(mode==Truth || mode==Falsehood){
            check(a[1].type==VALUE_BOOL,"真偽値を指定してください");
            if(a[1].boolean!=(mode==Truth)) item.reason=mode==Truth?"期待: true":"期待: false";
        } else {
            auto diff=difference(a[1],a[2]);
            if(mode==Equal && !diff.empty()) item.reason="$"+diff;
            if(mode==Different && diff.empty()) item.reason="不一致を期待しましたが一致: "+describe(a[1]);
        }
    } catch(const exception& e){item.reason=errorText=e.what();}
    if(!item.reason.empty() && item.location.line)
        item.reason=item.location.file+":"+to_string(item.location.line)+" "+item.reason;
    results.push_back(item);
    return hajimu_bool(item.reason.empty());
}
static Value failures(int,Args){
    auto out=hajimu_array();
    for(const auto& t:results) if(!t.reason.empty()){
        auto row=hajimu_array();
        hajimu_array_push(&row,textValue(t.label));
        hajimu_array_push(&row,textValue(t.reason));
        hajimu_array_push(&out,row);
    }
    return out;
}
static int failed(){
    return count_if(results.begin(),results.end(),[](const Case& t){return !t.reason.empty();});
}
static Value report(int,Args){
    auto result=hajimu_array(),names=hajimu_array();
    for(auto& t:results) if(!t.reason.empty()) hajimu_array_push(&names,textValue(t.label));
    hajimu_array_push(&result,hajimu_number(results.size()));
    hajimu_array_push(&result,hajimu_number(failed()));
    hajimu_array_push(&result,names);
    return result;
}
static Value junit(int,Args a){
    ostringstream out;
    out<<"<testsuite name='Hajimu' tests='"<<results.size()<<"' failures='"<<failed()<<"'>\n";
    for(auto& t:results){
        out<<"<testcase name=\""<<escapeXml(t.label)<<"\"";
        if(t.location.line)
            out<<" file=\""<<escapeXml(t.location.file)<<"\" line=\""<<t.location.line<<"\"";
        out<<">";
        if(!t.reason.empty()) out<<"<failure>"<<escapeXml(t.reason)<<"</failure>";
        out<<"</testcase>\n";
    }
    return writeFile(str(a[0]),out.str()+"</testsuite>\n");
}
static Value passed(int,Args){return hajimu_bool(!results.empty() && !failed());}
static Value reset(int,Args){results.clear();nextLocation={};return hajimu_bool(true);}
// テストの乱数系列は処理系や標準ライブラリの乱数実装に依存させない。
static thread_local uint64_t testSeed;
static uint64_t nextRandom(){
    uint64_t z=(testSeed+=UINT64_C(0x9e3779b97f4a7c15));
    z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
    z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);
    return z^(z>>31);
}
static Value seededIntegers(int,Args a){
    double seed=num(a[0]);
    check(seed>=0 && seed<=4294967295.0 && floor(seed)==seed,"seedはu32整数です");
    int lo=integer(a[1],INT32_MIN,INT32_MAX),hi=integer(a[2],INT32_MIN,INT32_MAX);
    int n=integer(a[3],0,100000);
    check(lo<=hi,"整数範囲が逆です");
    testSeed=static_cast<uint64_t>(seed);
    uint64_t width=uint64_t(int64_t(hi)-int64_t(lo))+1;
    // 下位剰余による偏りを除く（符号なし算術のwrapはC++で定義されている）。
    uint64_t threshold=(uint64_t(0)-width)%width;
    auto out=hajimu_array();
    for(int i=0;i<n;i++){
        uint64_t bits;
        do { bits=nextRandom(); } while(bits<threshold);
        hajimu_array_push(&out,hajimu_number(int64_t(lo)+int64_t(bits%width)));
    }
    return out;
}
static Value recordContract(string label,string reason){
    Location location=std::exchange(nextLocation,Location{});
    if(!reason.empty() && location.line)
        reason=location.file+":"+to_string(location.line)+" "+reason;
    results.push_back({std::move(label),std::move(reason),std::move(location)});
    return hajimu_bool(results.back().reason.empty());
}
static Value property(int,Args a){
    string label=str(a[0]);
    int n=len(a[1]); double seed=num(a[2]);
    check(n>0 && n<=100000 && seed>=0 && seed<=4294967295.0 && floor(seed)==seed,
          "ケース数またはseedが範囲外です");
    for(int i=0;i<n;i++) check(at(a[1],i).type==VALUE_BOOL,"各ケースに真偽値を指定してください");
    for(int i=0;i<n;i++){
        if(!at(a[1],i).boolean)
            return recordContract(label,"seed="+to_string(uint64_t(seed))+" case="+to_string(i)+" で失敗");
    }
    return recordContract(label,"");
}
static Value expectedFail(int,Args a){
    check(a[1].type==VALUE_BOOL,"真偽値が必要です");
    // XPASSは失敗にする。期待失敗をいつまでも残してよいことにはしない。
    return recordContract(str(a[0]),a[1].boolean?"期待失敗のケースが成功しました (XPASS)":"");
}
static Value snapshot(int,Args a){
    string label=str(a[0]),path=str(a[1]),actual=str(a[2]);
    const size_t cap=8*1024*1024;
    check(actual.size()<=cap,"snapshotサイズ上限");
    // 基準ファイルは読み取り専用。変更や新規作成はこのAPIの役割ではない。
    ifstream in(fs::u8path(path),ios::binary);
    if(!in) return recordContract(label,"snapshotを開けません");
    string expected; char chunk[8192];
    while(in){
        size_t n=static_cast<size_t>(in.read(chunk,sizeof(chunk)).gcount());
        if(n>cap-expected.size()) return recordContract(label,"snapshotサイズ上限");
        expected.append(chunk,n);
    }
    if(in.bad()) return recordContract(label,"snapshot読込失敗");
    size_t same=0;
    while(same<min(expected.size(),actual.size()) && expected[same]==actual[same]) same++;
    return recordContract(label, expected==actual?"":"snapshot差分 byte="+to_string(same)+
                          " 実測bytes="+to_string(actual.size())+" 期待bytes="+to_string(expected.size()));
}
static string diffNear(const Value& a,const Value& b,double absTol,double relTol,int depth=0){
    check(depth<64,"比較対象が深すぎます");
    if(a.type==VALUE_NUMBER && b.type==VALUE_NUMBER){
        double x=num(a),y=num(b);
        // overflowした差は不合格。相対誤差との比較も有限の許容差だけを使う。
        if(!(fabs(x-y)<=max(absTol,relTol*max(fabs(x),fabs(y)))))
            return " 実測: "+describe(a)+" 期待: "+describe(b);
        return "";
    }
    if(a.type==VALUE_ARRAY && b.type==VALUE_ARRAY && len(a)==len(b)){
        for(int i=0;i<len(a);i++){
            string d=diffNear(at(a,i),at(b,i),absTol,relTol,depth+1);
            if(!d.empty()) return "["+to_string(i)+"]"+d;
        }
        return "";
    }
    if(a.type==VALUE_DICT && b.type==VALUE_DICT){
        map<string,int> actual;
        for(int i=0;i<a.dict.length;i++) actual.emplace(a.dict.keys[i],i);
        for(int i=0;i<b.dict.length;i++){
            auto it=actual.find(b.dict.keys[i]);
            if(it==actual.end()) return "["+quoteText(b.dict.keys[i])+"] キーがありません";
            string d=diffNear(a.dict.values[it->second],b.dict.values[i],absTol,relTol,depth+1);
            if(!d.empty()) return "["+quoteText(it->first)+"]"+d;
            actual.erase(it);
        }
        return actual.empty()?"":"["+quoteText(actual.begin()->first)+"] 余分なキーです";
    }
    return difference(a,b,depth);
}
static Value differential(int,Args a){
    double ab=num(a[3]),rel=num(a[4]);
    check(ab>=0 && rel>=0 && rel<1,"許容差が範囲外です");
    string d=diffNear(a[1],a[2],ab,rel);
    return recordContract(str(a[0]),d.empty()?d:"$"+d);
}
static Value monotonic(int,Args){
    using namespace chrono;
    return hajimu_number(duration<double,milli>(steady_clock::now().time_since_epoch()).count());
}
static Value budget(int,Args a){
    double elapsed=num(a[1]),limit=num(a[2]);
    check(elapsed>=0 && limit>=0,"時間は0以上です");
    return recordContract(str(a[0]),elapsed<=limit?"":"制限時間超過 "+scalar(a[1])+"ms > "+scalar(a[2])+"ms");
}
PLUGIN("hajimu_test",
       API("種付き整数","seeded_integers",seededIntegers,4),API("性質検査","property",property,3),
       API("期待失敗","expected_failure",expectedFail,2),API("基準比較","snapshot",snapshot,3),
       API("差分近似","differential",differential,5),
       API("単調時刻","monotonic_ms",monotonic,0),API("時間予算","time_budget",budget,3),
       API("一致","equal",expect<Equal>,3),API("不一致","not_equal",expect<Different>,3),
       API("相対近似","close",expect<Close>,5),API("失敗詳細","failures",failures,0),
       API("検証位置","location",locate,2),
       API("近似","near",expect<Near>,4),API("真を確認","is_true",expect<Truth>,2),
       API("偽を確認","is_false",expect<Falsehood>,2),API("集計","report",report,0),
       API("全合格","passed",passed,0),API("結果保存","junit",junit,1),API("初期化","reset",reset,0))
