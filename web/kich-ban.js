/* Chuẩn kịch bản test (30/12): chuẩn hóa menu, kiemKichBan (K1–K10), thống kê theo phân hệ, ghép bản soạn lại vào kịch bản đang có.
   Dùng chung cho trang (nhúng ở #kb-js bằng tools/embed_kit.py) và dòng lệnh (tools/kiem_kich_ban.js). Không đụng DOM, không gọi mạng. */
var KBT=(function(){
  var MODS={edusoft:['CHUNG','QLHT','QLNS','KHGD','KLGD','QLTS','QLSV','QKTX','DKMH','LTHI','QLTV','DIEM','QLTN','KSDG','NCKH','SAE','DTNH','PVLD'],
            netweb:['CHUNG','QTRI','SV','GV','PH','KHACH','TS']};
  var LOI={K1:'Mã kịch bản hoặc phân hệ sai mẫu',K2:'Menu trống hoặc không có trong phân công / danh mục menu',K3:'Điều kiện đầu vào không mở đầu bằng câu CHUNG-001',
           K4:'Ít hơn 2 bước, hoặc có bước thiếu phần "→ thấy gì"',K5:'Bước có từ mơ hồ',K6:'Kết quả mong muốn không ghi (Theo …) mà cũng không có câu cần xác nhận',
           K7:'Thiếu dữ liệu vào / ra, hoặc "dùng tiếp ở" trỏ tới mã không có',K8:'Thao tác dùng chung mà không ghi cách hoàn tác',K9:'Có mật khẩu hoặc đường dẫn .exe',K10:'Trùng menu và tên với kịch bản khác'};
  var RISK={'an-toan':'An toàn','ghi-du-lieu':'Ghi dữ liệu','dung-chung':'Dùng chung'};
  var MO_DAU='Đã mở Edusoft và đăng nhập theo CHUNG-001; đang chọn ';
  function bo(s){return String(s==null?'':s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d');}
  /* khóa so menu: không phân biệt hoa thường, dấu, khoảng trắng, dấu chấm cuối. Bỏ KÝ TỰ ngoặc nhưng giữ chữ trong ngoặc:
     "Bảng điểm (HK)" và "Bảng điểm (CC)" là hai menu, còn menu bị ngoặc cả dòng trên sheet vẫn nhận ra. */
  var nho={},soNho=0;
  function khoa(s){s=String(s==null?'':s);if(nho[s]!==undefined)return nho[s];
    if(soNho>20000){nho={};soNho=0;}soNho++;
    return nho[s]=bo(s).replace(/[()]/g,'').split('/').map(function(x){return x.replace(/\s+/g,' ').trim().replace(/\s*\.+$/,'');}).filter(Boolean).join('/');}
  function dep(s){return String(s==null?'':s).split('/').map(function(x){return x.replace(/\s+/g,' ').trim();}).filter(Boolean).join(' / ');}
  function chu(x){return String(x==null?'':x).trim();}
  function mang(x){return Array.isArray(x)?x:[];}
  /* từ mơ hồ: nút tên "OK" / "…" là tên có thật nên bỏ ra trước khi dò */
  function moHo(s){s=chu(s).replace(/["“”'](OK|…|\.\.\.)["“”']/g,'').replace(/nút\s+(OK\b|…|\.\.\.)/gi,'');
    var m=/kiểm tra đúng|hiển thị đúng|bình thường|như mong đợi|…/i.exec(s)||/(?:^|[^A-Za-zÀ-ỹ])(OK)(?![A-Za-zÀ-ỹ])/.exec(s);return m?(m[1]||m[0]):'';}
  function hoSo(sc){return [sc.title,sc.precondition,sc.expected,sc.cleanup,sc.docRef].concat(mang(sc.steps),mang(sc.needConfirm),[(sc.dataFlow||{}).in,(sc.dataFlow||{}).out],
    mang(sc.altFlows).reduce(function(a,x){x=x||{};return a.concat([x.name,x.condition,x.expected],mang(x.steps));},[])).map(chu).filter(Boolean).join('\n');}
  /* nc = {menus:{<khóa>:1} | null (chưa có danh mục thì chỉ xét trống), codes:{<sản phẩm>:{<mã>:1}}, trung:{<khóa menu>|<tên>:số}} */
  function nguCanh(list,menus){var c={menus:menus||null,codes:{edusoft:{},netweb:{}},trung:{}};
    mang(list).forEach(function(s){if(!s)return;(c.codes[s.product]=c.codes[s.product]||{})[s.code]=1;var k=dauTrung(s);c.trung[k]=(c.trung[k]||0)+1;});return c;}
  function dauTrung(s){return (s.product||'')+'|'+khoa(s.menu)+'|'+bo(s.title).replace(/\s+/g,' ').trim();}
  function tapMenu(){var o={};Array.prototype.forEach.call(arguments,function(l){mang(l).forEach(function(m){var k=khoa(m);if(k)o[k]=1;});});return o;}
  function kiemKichBan(sc,nc){sc=sc||{};nc=nc||nguCanh([sc]);var ra=[],them=function(ma,ct){ra.push({ma:ma,chu:LOI[ma]+(ct?': '+ct:'')});},goc=sc.code==='CHUNG-001'&&sc.product!=='netweb';
    var ph=MODS[sc.product]||[];
    if(!/^[A-Z]+-\d{3}$/.test(chu(sc.code)))them('K1',chu(sc.code)||'chưa có mã');else if(ph.indexOf(sc.module)<0)them('K1','phân hệ '+(sc.module||'trống')+' không thuộc '+(sc.product==='netweb'?'Netweb':'Edusoft'));
    if(!goc){var k=khoa(sc.menu);if(!k)them('K2','trống');else if(nc.menus&&!nc.menus[k])them('K2',chu(sc.menu));
      if(sc.product==='netweb'?!/CHUNG-001/.test(chu(sc.precondition).split(/[.\n]/)[0]):chu(sc.precondition).indexOf(MO_DAU)!==0)them('K3');}
    var st=mang(sc.steps).map(chu).filter(Boolean),thieu=[],mh=[];
    st.forEach(function(s,i){if(s.indexOf('→')<0)thieu.push(i+1);var m=moHo(s);if(m)mh.push((i+1)+' ("'+m+'")');});
    if(st.length<2)them('K4',st.length+' bước');else if(thieu.length)them('K4','bước '+thieu.join(', '));
    if(mh.length)them('K5','bước '+mh.join(', '));
    if(!/\(\s*Theo\s+[^)]+/i.test(chu(sc.expected))&&!mang(sc.needConfirm).map(chu).filter(Boolean).length)them('K6');
    var f=sc.dataFlow||{},co=nc.codes[sc.product]||{},sai=mang(f.next).filter(function(c){return !co[c];}),v=[];
    if(!chu(f.in))v.push('thiếu dữ liệu vào');if(!chu(f.out))v.push('thiếu dữ liệu ra');if(sai.length)v.push('không có '+sai.join(', '));if(v.length)them('K7',v.join('; '));
    if(sc.risk==='dung-chung'&&!chu(sc.cleanup))them('K8');
    var t=hoSo(sc);if(/(mật khẩu|password)\s*(là|:|=)\s*["“']?(?![<{(])[^\s,.;"”']+/i.test(t))them('K9','mật khẩu kèm giá trị');else if(/[A-Za-z]:\\[^\n"]*\.exe/i.test(t))them('K9','đường dẫn .exe');
    if(khoa(sc.menu)&&nc.trung[dauTrung(sc)]>1)them('K10');
    return ra;}
  /* thống kê theo phân hệ; items = menu phân công [{product,module,group,menu,scenarioIds}] (có thể trống) */
  function thongKe(list,menus,items){var nc=nguCanh(list,menus),ph={},ds=[],lay=function(p,m){var k=p+':'+m;if(!ph[k]){ph[k]={product:p,module:m,so:0,sach:0,loi:{},menuTrong:[],chuaGan:[]};ds.push(ph[k]);}return ph[k];},coMenu={},ct={};
    mang(items).forEach(function(it){coMenu[(it.product==='netweb'?'netweb':'edusoft')+'|'+khoa(it.menu)]=it;});var gan={},idGan={};mang(items).forEach(function(it){mang(it.scenarioIds).forEach(function(i){idGan[i]=1;});});
    mang(list).forEach(function(s){var o=lay(s.product||'?',s.module||'?'),l=kiemKichBan(s,nc),k=(s.product==='netweb'?'netweb':'edusoft')+'|'+khoa(s.menu);o.so++;if(!l.length)o.sach++;
      l.forEach(function(x){o.loi[x.ma]=(o.loi[x.ma]||0)+1;});if(l.length)ct[s.product+':'+s.code]=l;
      if(coMenu[k])gan[k]=1;else if(mang(items).length&&!idGan[s.id])o.chuaGan.push(s.code);});
    mang(items).forEach(function(it){var p=it.product==='netweb'?'netweb':'edusoft';if(!gan[p+'|'+khoa(it.menu)]&&!mang(it.scenarioIds).length)lay(p,it.module||it.group||'?').menuTrong.push(it.menu);});
    var tt=MODS.edusoft.map(function(m){return 'edusoft:'+m;}).concat(MODS.netweb.map(function(m){return 'netweb:'+m;})),vt=function(o){var i=tt.indexOf(o.product+':'+o.module);return i<0?99:i;};
    return {ds:ds.sort(function(a,b){return vt(a)-vt(b);}),chiTiet:ct};}
  /* ---------- ghép bản soạn lại vào kịch bản đang có ---------- */
  var NOI_DUNG=['title','menu','menuCode','precondition','steps','expected','altFlows','dataFlow','cleanup','docRef','risk','needConfirm'];
  function coLenh(s){return !!s&&(mang(s.auto).some(function(a){return Array.isArray(a)?a.length:chu(a);})||mang(s.altFlows).some(function(x){return x&&mang(x.auto).length;}));}
  function doiMa(v,ma){if(typeof v==='string')return v.replace(/\b[A-Z]{2,}-\d{3}\b/g,function(c){return ma[c]||c;});
    if(Array.isArray(v))return v.map(function(x){return doiMa(x,ma);});if(v&&typeof v==='object'){var o={};Object.keys(v).forEach(function(k){o[k]=doiMa(v[k],ma);});return o;}return v;}
  function bang(a,b){var d=function(x){return JSON.stringify(x===undefined||x===null?'':x,function(k,v){return v&&typeof v==='object'&&!Array.isArray(v)?Object.keys(v).sort().reduce(function(o,y){o[y]=v[y];return o;},{}):v;});};return d(a)===d(b);}
  /* mỗi bản mới tìm kịch bản cũ cùng sản phẩm, cùng menu (nhiều bản thì lấy bản cùng mã, rồi bản đã có lượt chạy).
     Có bản cũ: GIỮ id, mã, trạng thái, kết quả chạy; mã nhắc trong nội dung đổi theo mã đang dùng. Không có: dùng mã trong file, bị trùng thì lấy số kế tiếp. */
  function ghep(moi,cu){var theo={},dung={},max={},daLay={},ma={},cap=[];
    mang(cu).forEach(function(s){var p=s.product==='netweb'?'netweb':'edusoft',k=p+'|'+khoa(s.menu);(theo[k]=theo[k]||[]).push(s);dung[p+'|'+s.code]=1;var m=/^([A-Z]+)-(\d+)$/.exec(s.code||'');if(m)max[p+'|'+m[1]]=Math.max(max[p+'|'+m[1]]||0,+m[2]);});
    var ten=function(s){return bo(s.title).replace(/\s+/g,' ').trim();};
    mang(moi).forEach(function(n){var p=n.product==='netweb'?'netweb':'edusoft',l=(theo[p+'|'+khoa(n.menu)]||[]).filter(function(s){return !daLay[s.id];}),c=null;
      l.sort(function(a,b){var d=function(s){return (s.code===n.code?8:0)+(ten(s)===ten(n)?4:0)+(s.lastRun?2:0)+(/^[A-Z]+-\d{3}$/.test(s.code||'')?1:0);};return d(b)-d(a);});
      if(l.length){c=l[0];daLay[c.id]=1;}cap.push({moi:n,cu:c,p:p});});
    cap.forEach(function(x){if(x.cu){ma[x.p+'|'+x.moi.code]=x.cu.code;return;}var c=x.moi.code,pre=(/^([A-Z]+)-/.exec(c||'')||[0,x.moi.module])[1];
      if(!c||dung[x.p+'|'+c]){max[x.p+'|'+pre]=(max[x.p+'|'+pre]||0)+1;c=pre+'-'+String(max[x.p+'|'+pre]).padStart(3,'0');}
      else{var so=+c.split('-').pop();max[x.p+'|'+pre]=Math.max(max[x.p+'|'+pre]||0,so||0);}
      dung[x.p+'|'+c]=1;ma[x.p+'|'+x.moi.code]=c;});
    return cap.map(function(x){var bd={};Object.keys(ma).forEach(function(k){if(k.indexOf(x.p+'|')===0)bd[k.slice(x.p.length+1)]=ma[k];});
      var nd=doiMa(NOI_DUNG.reduce(function(o,k){if(x.moi[k]!==undefined)o[k]=x.moi[k];return o;},{}),bd),c=x.cu,kq,giu=[];nd.menu=dep(nd.menu);
      if(c){kq=JSON.parse(JSON.stringify(c));delete kq.banTruoc;
        if(coLenh(c)){giu=['steps','altFlows','expected'];}                       /* bước đang gắn lệnh tự động từng dòng: đổi chữ là lệch lệnh */
        Object.keys(nd).forEach(function(k){if(giu.indexOf(k)<0)kq[k]=nd[k];});kq.module=x.moi.module||c.module;}
      else{kq=Object.assign({product:x.p,module:x.moi.module,code:ma[x.p+'|'+x.moi.code],status:'notrun',process:'',actual:''},nd);}
      var doi=c?NOI_DUNG.filter(function(k){return !bang(c[k],kq[k]);}):NOI_DUNG.filter(function(k){return kq[k]!==undefined;});
      return {moi:x.moi,cu:c,kq:kq,maFile:x.moi.code,ma:kq.code,doiMa:!!c&&c.code!==x.moi.code,giuBuoc:giu.length>0,doi:doi};});}
  function banTruoc(c){var o={};NOI_DUNG.concat(['module']).forEach(function(k){o[k]=c[k]===undefined?null:JSON.parse(JSON.stringify(c[k]));});return o;}
  return {MODS:MODS,LOI:LOI,RISK:RISK,MO_DAU:MO_DAU,NOI_DUNG:NOI_DUNG,khoa:khoa,dep:dep,nguCanh:nguCanh,tapMenu:tapMenu,kiemKichBan:kiemKichBan,thongKe:thongKe,ghep:ghep,banTruoc:banTruoc,coLenh:coLenh,moHo:moHo};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=KBT;
