#define PACKAGE_VERSION "0.4.0"
#include "common.hpp"
#include "output.hpp"
#include <utility>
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
PLUGIN("hajimu_test",API("一致","equal",expect<Equal>,3),API("不一致","not_equal",expect<Different>,3),
       API("相対近似","close",expect<Close>,5),API("失敗詳細","failures",failures,0),
       API("検証位置","location",locate,2),
       API("近似","near",expect<Near>,4),API("真を確認","is_true",expect<Truth>,2),
       API("偽を確認","is_false",expect<Falsehood>,2),API("集計","report",report,0),
       API("全合格","passed",passed,0),API("結果保存","junit",junit,1),API("初期化","reset",reset,0))
