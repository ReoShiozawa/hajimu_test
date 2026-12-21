#define PACKAGE_VERSION "0.3.0"
#include "common.hpp"
#include "output.hpp"
struct Case {string label,reason;};
static thread_local vector<Case> results;
static bool same(const Value& x,const Value& y,int depth=0){
    check(depth<64,"比較する配列が深すぎます");
    if(x.type!=y.type) return false;
    if(x.type==VALUE_ARRAY){
        if(len(x)!=len(y)) return false;
        for(int i=0;i<len(x);i++) if(!same(at(x,i),at(y,i),depth+1)) return false;
        return true;
    }
    return scalar(x)==scalar(y) || (x.type==VALUE_NUMBER && x.number==y.number);
}

static string describe(const Value& x,int depth=0){
    if(x.type!=VALUE_ARRAY) return x.type==VALUE_NULL?"null":scalar(x);
    if(depth>=3) return "[...]";
    string s="[";
    for(int i=0;i<min(6,len(x));i++){
        if(i) s+=", ";
        s+=describe(at(x,i),depth+1);
    }
    return s+(len(x)>6?", ...]":"]");
}
enum Mode {Equal, Different, Near, Truth, Falsehood};
template<Mode mode> static Value expect(int,Args a){
    Case item{str(a[0]),""};
    try {
        bool ok;
        if(mode==Near){
            double delta=num(a[3]);
            check(delta>=0,"許容差は0以上です");
            ok=abs(num(a[1])-num(a[2]))<=delta;
        } else if(mode==Truth || mode==Falsehood){
            check(a[1].type==VALUE_BOOL,"真偽値を指定してください");
            ok=a[1].boolean==(mode==Truth);
        } else ok=same(a[1],a[2])==(mode==Equal);
        if(!ok){
            string expected=mode==Truth?"true":mode==Falsehood?"false":describe(a[2]);
            item.reason="実測: "+describe(a[1])+(mode==Different?" 不一致を期待: ":" 期待: ")+expected;
            if(mode==Near) item.reason+=" 許容差: "+scalar(a[3]);
        }
    } catch(const exception& e){item.reason=errorText=e.what();}
    results.push_back(item);
    return hajimu_bool(item.reason.empty());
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
        out<<"<testcase name=\""<<escapeXml(t.label)<<"\">";
        if(!t.reason.empty()) out<<"<failure>"<<escapeXml(t.reason)<<"</failure>";
        out<<"</testcase>\n";
    }
    return writeFile(str(a[0]),out.str()+"</testsuite>\n");
}
static Value passed(int,Args){return hajimu_bool(!results.empty() && !failed());}
static Value reset(int,Args){results.clear();return hajimu_bool(true);}
PLUGIN("hajimu_test",API("一致","equal",expect<Equal>,3),API("不一致","not_equal",expect<Different>,3),
       API("近似","near",expect<Near>,4),API("真を確認","is_true",expect<Truth>,2),
       API("偽を確認","is_false",expect<Falsehood>,2),API("集計","report",report,0),
       API("全合格","passed",passed,0),API("結果保存","junit",junit,1),API("初期化","reset",reset,0))
