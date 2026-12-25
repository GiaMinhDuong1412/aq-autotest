/* Quy tắc phân tích case ACS (bản JavaScript của plan_rules.py – biểu thức đọc từ khối #plan-rules, sửa ở plan_rules.py).
   PLAN.phanTich(chữ case, danh mục menu) · PLAN.kiemPlan(plan, chữ case, bản test, danh mục, kết quả phân tích)
   python tools/thu_plan_rules.py kiểm hai bản phải ra cùng kết quả. */
var PLAN=(function(){
  var D={},R={},DUNG={},W='[\\p{L}\\p{N}_]',B='(?:(?<!'+W+')(?='+W+')|(?<='+W+')(?!'+W+'))';
  /* \b và \w của JavaScript không hiểu chữ Việt → đổi sang lớp Unicode */
  function rx(p,co){var o='',lop=false;for(var i=0;i<p.length;i++){var c=p[i];if(c==='\\'){var n=p[++i];o+=n==='b'&&!lop?B:n==='w'?(lop?'\\p{L}\\p{N}_':W):(/["'`]/.test(n)?'':'\\')+n;continue;}
      if(c==='['&&!lop)lop=true;else if(c===']'&&lop)lop=false;o+=c;}return new RegExp(o,(co||'')+'u');}
  function nap(d){D=d;Object.keys(d.MAU).forEach(function(k){var c=d.MAU[k][1].replace('g','');R[k]={t:rx(d.MAU[k][0],c),g:rx(d.MAU[k][0],c+'g'),d:rx('^(?:'+d.MAU[k][0]+')',c.replace('m','')),h:rx('^(?:'+d.MAU[k][0]+')$',c.replace('m',''))};});DUNG={};d.DUNG.forEach(function(x){DUNG[x]=1;});}
  function co(k,s){return R[k].t.test(s);}
  function thay1(k,s,v){return s.replace(R[k].t,v);}
  var LET=rx('\\w','');
  function strip(s,cs){var a=0,b=s.length;while(a<b&&cs.indexOf(s[a])>=0)a++;while(b>a&&cs.indexOf(s[b-1])>=0)b--;return s.slice(a,b);}
  function chuan(s){return String(s||'').normalize('NFC').toLowerCase().replace(/[“”"'‘’`*]/g,'').replace(/[–—]/g,'-').replace(/\s+/g,' ').trim();}
  function boAnh(s){return s.replace(/\[IMAGE:[^\]]*\]/g,'');}
  function tachPhan(t){var ra={},ten='Đầu case';String(t||'').normalize('NFC').replace(/\r/g,'').split('\n').forEach(function(d){var m=d.trim().match(/^\[([^\]:]+)\]$/);
      if(m&&m[1][0]!==' '&&!/^[A-Z]{3}/.test(m[1])){ten=m[1].trim();if(!ra[ten])ra[ten]=[];}else (ra[ten]=ra[ten]||[]).push(d);});
    Object.keys(ra).forEach(function(k){ra[k]=boAnh(ra[k].join('\n')).trim();});return ra;}
  function theoNhom(phan){var ra={};D.THU_TU.forEach(function(n){ra[n]='';});Object.keys(phan).forEach(function(k){var n=D.NHOM[k];if(n)ra[n]+='\n'+phan[k].replace(R.cau_mau.g,'');});return ra;}
  function kd(p){return chuan(p).replace(/\s*(?:\/|>|→)\s*/g,'/').replace(/\s*[.:]\s*(?=\/|$)/g,'');}
  var NHO={k:null};
  function khoaDm(dm){if(NHO.k!==dm||NHO.n!==dm.length){var o={};dm.forEach(function(x){var d=typeof x==='string'?x:(x.path||x.duong_dan),q=kd(d);(o[q.split('/')[0]]=o[q.split('/')[0]]||[]).push([q,d.replace(/\s*\/\s*/g,' / ').trim()]);});
      Object.keys(o).forEach(function(k){o[k].sort(function(a,b){return b[0].length-a[0].length;});});NHO={k:dm,n:dm.length,o:o};}return NHO.o;}
  function catDm(tho,dm){var q=kd(tho),l=khoaDm(dm)[q.split('/')[0]]||[];for(var i=0;i<l.length;i++){var d=l[i][0],c=q.charAt(d.length);if(q.startsWith(d)&&d.indexOf('/')>=0&&!(c==='/'||(c&&LET.test(c))))return l[i][1];}return null;}
  function timMenu(nhom,dm){var ra=[],thay={};D.THU_TU.forEach(function(n){var t=nhom[n],m;R.duong_dan.g.lastIndex=0;while((m=R.duong_dan.g.exec(t))){if(!m[0]){R.duong_dan.g.lastIndex++;continue;}
      var tho=m[1],dau=m.index+m[0].length-tho.length,k=dm&&dm.length?catDm(tho,dm):null,s=k||strip(tho.split(R.het_menu.t)[0],' ,'),cap=s.split(R.ngan.g).map(function(c){return c.trim();}).filter(Boolean),q=kd(cap.join('/'));
      if(cap.length<2||thay[q])continue;thay[q]=1;var doan=t.slice(Math.max(0,dau-400),dau).toLowerCase();
      ra.push({menu:cap.join(' / '),vai_tro:co('tham_chieu',t.slice(Math.max(0,dau-80),dau))?'tham-chieu':co('chuan_bi',cap[cap.length-1])?'chuan-bi':'thao-tac',nguon:n,trong_danh_muc:!!k,web:!k&&doan.lastIndexOf('netweb')>doan.lastIndexOf('edusoft')});}});return ra;}
  function noiTest(nhom,menu,banKhac){var ra={};[['edusoft','dau_edu'],['web','dau_web'],['mau-in','dau_in']].forEach(function(z){var ten=z[0];
      for(var i=0;i<3;i++){var n=D.THU_TU[i],c=tach(nhom[n]).filter(function(x){return co(z[1],x)&&!co('khong_tinh',x);});
        if(ten!=='mau-in')c=menu.filter(function(x){return x.nguon===n&&x.vai_tro!=='tham-chieu'&&x.web===(ten==='web');}).map(function(x){return x.menu;}).concat(c);
        if(c.length){ra[ten]={nguon:n,bang_chung:c[0].slice(0,160),chac:n!=='BA'||(ten==='edusoft'&&menu.some(function(x){return x.nguon===n&&x.trong_danh_muc;}))};break;}}});
    if(!ra.web&&banKhac)ra.web={nguon:'DEV',bang_chung:banKhac,chac:true};if(ra.web&&ra.web.chac&&ra.edusoft&&ra.edusoft.nguon==='BA')ra.edusoft.chac=false;return ra;}
  function phienBan(phan){var a=(phan['Chi tiết xử lý']||'').match(R.phien_ban.g);if(!a)a=((phan['Trả lời khách']||'')+'\n'+(phan['Đầu case']||'')).match(R.phien_ban.g),a=a&&a.slice(0,1);
    if(a)return a[a.length-1].toUpperCase();var m=(phan['Chi tiết xử lý']||'').match(R.phien_ban_khac.g);return m?m[m.length-1]:null;}
  function sanSang(phan){return co('cho_khach',phan['Trả lời khách']||'')?'đang chờ khách bổ sung thông tin':phienBan(phan)?null:'chưa ghi phiên bản có bản sửa';}
  function banDu(a,b){var x=String(a||'').match(R.phien_ban.t),y=String(b||'').match(R.phien_ban.t);if(!x||!y)return null;for(var i=1;i<5;i++)if(x[i]!==y[i])return x[i]>y[i];return true;}
  function tach(t){var ra=[];String(t||'').split('\n').forEach(function(d){var ng=0,dau=0;for(var i=0;i<d.length;i++){var c=d[i];if('([{'.indexOf(c)>=0)ng++;else if(')]}'.indexOf(c)>=0)ng=Math.max(0,ng-1);
        else if(!ng&&(c===';'||(c==='.'&&/^\.\s+[A-ZÀ-ỸĐ"“\d]/.test(d.slice(i))&&!CUOI.test(d.slice(dau,i))))){ra.push(d.slice(dau,i+1));dau=i+1;}}ra.push(d.slice(dau));});return ra.map(function(x){return x.trim();}).filter(Boolean);}
  var CUOI=rx('^\\s*\\(?\\d{1,2}$|\\b(?:vd|tr)$','');
  function tu(s){var o={},l=[];(chuan(s).match(R.tu.g)||[]).forEach(function(w){if((w.length>=2||/^\d+$/.test(w))&&!DUNG[w]&&!o[w]){o[w]=1;l.push(w);}});l.co=o;return l;}
  function giao(a,b){return a.filter(function(w){return b.co[w];}).length;}
  function hoa(s){return s.slice(0,1).toUpperCase()+s.slice(1);}
  function gon(c){var m=c.match(R.hieu_chinh.d),s=m?(m[1]?m[1]+': ':'')+c.slice(m[0].length):c;s=s.replace(R.da_xoa.d,'Không còn ').replace(R.loi_goi.d,'');m=s.match(R.bo_sung.d);if(m)s='Có '+s.slice(m[0].length);return hoa(strip(s,' .;,:–-'));}
  function boDau(s){for(var i=0;i<3;i++){var t=thay1('dau_dong',s,'');if(t===s)break;s=t;}return s.trim();}
  function che(s){return s.replace(/[“"][^”"]*[”"]|\([^)]*\)/g,function(x){return '_'.repeat(x.length);});}
  function kieu(s){return co('k_doi_chung',s)?'doi-chung':co('k_khong_doi',s)?'khong-doi':co('k_chan',s)?'chan':co('k_bien',s)?'bien':'dung-yeu-cau';}
  function noiCua(s,menu,ds,truoc){var web=co('dau_web',s)||co('dau_sv',s);if(co('dau_in',s)&&ds.indexOf('mau-in')>=0&&!co('khong_tinh',s))return 'mau-in';if(web&&ds.indexOf('web')>=0)return 'web';
    if(ds.indexOf('edusoft')>=0&&(co('dau_edu',s)||menu.some(function(x){var p=x.menu.split(' / ');return !x.web&&chuan(s).indexOf(chuan(p[p.length-1]))>=0;})))return 'edusoft';return ds.indexOf(truoc)>=0?truoc:ds[0]||'edusoft';}
  function rutMuc(phan,menu,noi){var ks=['edusoft','web','mau-in'],ds=ks.filter(function(k){return noi[k]&&noi[k].chac;});if(!ds.length)ds=ks.filter(function(k){return noi[k];});
    var ra=[],thao=[],bo=[],thay=[],so=function(t){return t.filter(function(w){return /\d{3}/.test(w);});};
    function trung(s){var t=tu(s),a=so(t);return !!t.length&&thay.some(function(u){var b=so(u);return a.length===b.length&&giao(a,Object.assign(b,{co:u.co}))===a.length&&giao(t,u)>=.8*Math.min(t.length,u.length)&&Math.abs(t.length-u.length)<=.6*Math.max(t.length,u.length);});}
    function doc(ten,chi){var cum=0,tenCum='',truoc=ds[0]||'',hoi=false,cha='',moTa=false;
      (phan[ten]||'').replace(R.cau_mau.g,'').split('\n').forEach(function(dong){var d=dong.trim();if(!d)return;
        if(co('muc_hoi',d)){hoi=true;return;}
        if(co('muc_mo_ta',d)||co('muc_giai_phap',d)){moTa=co('muc_mo_ta',d);return;}if(moTa)return;
        if(co('nhan',d)||/^\d{1,2}[./)]\s/.test(d)){cum++;tenCum=boDau(d).slice(0,80);if(!/^\s*\d/.test(d))hoi=false;}
        if(hoi&&!co('k_chan',d)&&!co('da_co',d))return;
        if(/^\d{1,2}[./)]\s/.test(d)&&d.length<90&&'.;:'.indexOf(d[d.length-1])<0&&!co('quan_sat',che(d))&&!R.bo_sung.d.test(tenCum))return;
        var noiDong='',gach=/^[-–•+]/.test(d);
        tach(d).forEach(function(cau){var s=boDau(cau);if(s.length<12||co('tieu_de',s)||s.endsWith('?')||co('mo_ta',s))return;
          if(co('ngoai',s)&&!co('khong_doi',s)){bo.push({phan:ten,trich:s});return;}if(co('bo_cau',s))return;
          var ng=function(x){return {phan:ten,trich:x};},n;
          if(GOI.test(cau)&&s.indexOf('→')>=0){var l=s.split('→').map(function(x){return strip(x,' .;');}),z=l.pop();n=noiCua(s,menu,ds,truoc);l.forEach(function(x){thao.push({noi:n,cum:cum,noi_dung:hoa(x),nguon:ng(x)});});
            ra.push({nhom:'check',noi:n,kieu:kieu(z),cum:cum,ten_cum:tenCum,noi_dung:gon(z),nguon:ng(z)});return;}
          n=noiCua(s,menu,ds,noiDong||truoc);noiDong=n;if(n!=='mau-in')truoc=n;
          var m=che(s),tt=m.match(R.thao_tac.t),qs=co('quan_sat',m),sau=tt&&qs&&co('ket_qua_dai',LET.test(m[tt[0].length-1]||'')?'_'+m.slice(tt[0].length):m.slice(tt[0].length));
          if(tt&&s.endsWith(':')){cha=hoa(strip(s,' .;,:'));return;}
          if(cha&&!qs&&gach&&!chi){if(!trung(s)){thay.push(tu(s));thao.push({noi:n,cum:cum,noi_dung:cha+': '+strip(s,' .;,'),nguon:ng(s)});}return;}
          if(!gach)cha='';if(s.endsWith(':'))return;
          if(tt&&!sau){if(!chi&&!trung(s)){thay.push(tu(s));thao.push({noi:n,cum:cum,noi_dung:hoa(strip(s.replace(R.loi_goi.d,''),' .;,')),nguon:ng(s)});}return;}
          if(!(qs||R.bo_sung.d.test(s)||R.hieu_chinh.d.test(s)||sau)||R.duong_dan.h.test(s))return;
          if(trung(s)||s.length>420)return;thay.push(tu(s));
          ra.push({nhom:'check',noi:n,kieu:kieu(s),cum:cum,ten_cum:tenCum,noi_dung:gon(s),nguon:ng(s)});});});}
    ['Hướng dẫn sử dụng','Các bước xử lý','Trả lời khách','Giải pháp AQ','Chi tiết xử lý'].forEach(function(t){doc(t);});if(ra.length<2)doc('Ghi chú dev',true);
    var ba=tachBa(phan['Tóm tắt yêu cầu']||'');ba.bo.forEach(function(x){bo.push({phan:'Tóm tắt yêu cầu',trich:x});});
    if(!ra.length){phan=Object.assign({},phan,{'Tóm tắt yêu cầu':ba.yeu_cau});doc('Tóm tắt yêu cầu',true);}
    if(ds.indexOf('mau-in')>=0&&!ra.some(function(x){return x.noi==='mau-in';})){thao.filter(function(x){return x.noi==='mau-in';}).forEach(function(b){var t=phan[b.nguon.phan]||'',i=t.indexOf(b.nguon.trich);
      if(i>=0)ra.forEach(function(x){if(x.nguon.phan===b.nguon.phan&&x.noi==='edusoft'&&t.indexOf(x.nguon.trich)>i)x.noi='mau-in';});});
      if(noi.edusoft&&ra.some(function(x){return x.noi==='mau-in';})&&!ra.some(function(x){return x.noi==='edusoft';}))noi.edusoft.qua_file=true;}
    return [ra,thao,bo];}
  var GOI=/^[^\p{L}\p{N}_]*gợi ý test/iu;
  function tachBa(t){var ra=[],giu=true,bo=[];t.split('\n').forEach(function(d){var k=chuan(boDau(d));
      if(k.length<60&&/^(?:hiện trạng|nguyên nhân|hướng xử lý|đề nghị kỹ thuật|cần (?:trường )?xác nhận|đường dẫn|ước lượng|ghi nhận|đã kiểm tra|trường phản ánh|các case liên quan)/.test(k))giu=false;
      else if(k.length<60&&/^(?:yêu cầu|đề xuất|phạm vi|lưu ý|hiển thị trên|công thức)/.test(k))giu=true;
      tach(d).forEach(function(c){if(co('ngoai',c)&&!/ảnh hưởng/.test(c))bo.push(boDau(c));});if(giu)ra.push(d);});return {yeu_cau:ra.join('\n'),bo:bo};}
  function yKhach(phan){var ds=[],cur=null;(phan['Yêu cầu từ khách hàng']||'').replace(R.cau_mau.g,'').split('\n').forEach(function(d){d=d.trim();if(!d)return;var m=d.match(R.so_y.d);
      if(m){cur={so:m[1],chu:d.slice(m[0].length).trim()};ds.push(cur);}else if(cur)cur.chu+='\n'+d;else if(ds.length&&ds[ds.length-1].so==='')ds[ds.length-1].chu+='\n'+d;else ds.push({so:'',chu:d});});
    var a=ds.filter(function(x){return x.so;});return a.length?a:ds.filter(function(x){return x.chu.length>25;});}
  function phuY(y,ra,bo,nhom){if(y.so){var r=rx('\\bý\\s*'+y.so+'\\b','i');for(var i=0;i<bo.length;i++)if(r.test(bo[i].trich))return ['bo',bo[i].trich];
      if(ra.some(function(x){return r.test(x.ten_cum||'')||r.test(x.nguon.trich);})||r.test(nhom.GIAI_PHAP))return ['du',''];}
    var t=tu(y.chu),h=0;ra.forEach(function(x){h=Math.max(h,giao(t,tu(x.noi_dung+'\n'+x.nguon.trich)));});return [h>=Math.min(3,Math.max(1,Math.floor(t.length/4)))?'du':'thieu',''];}
  function cauHoi(phan,nhom,noi,ra,bo,y){var o=[];
    function them(ai,hoi){var t=tu(hoi),tr=[].slice.call(arguments,2);if(ai==='Trường'&&o.some(function(x){var u=tu(x.cau_hoi);return x.hoi_ai===ai&&giao(t,u)>=.6*Math.min(t.length,u.length);}))return;
      o.push({hoi_ai:ai,cau_hoi:hoi,trich:tr.filter(Boolean).map(function(x){return x.slice(0,220);})});}
    var lam=[];['GIAI_PHAP','DEV'].forEach(function(k){tach(nhom[k]).forEach(function(c){if(c.length>20&&!co('bo_cau',c))lam.push([k,c]);});});
    bo.filter(function(b){return b.phan==='Tóm tắt yêu cầu'&&!/#\d{4,6}/.test(b.trich);}).forEach(function(b){var tb=tu(b.trich.replace(R.ngoai.g,'')),u=null;
      lam.forEach(function(z){var c=tu(z[1]),g=giao(tb,c);if(g>=4&&(!u||g/Math.sqrt(c.length)>u[0]))u=[g/Math.sqrt(c.length),z[0],z[1]];});
      if(u)them('BA + Dev','BA ghi phần này không làm trong case, nhưng '+D.TEN_NHOM[u[1]]+' lại nhắc tới. Có test trong case này không?',b.trich,u[2]);});
    if(!Object.keys(noi).length&&ra.length)them('BA','Case không nói rõ phải test ở đâu (Edusoft, web hay mẫu in).');
    Object.keys(noi).forEach(function(k){if(!noi[k].chac)them('BA','Chỉ BA nhắc tới '+({web:'web',edusoft:'Edusoft','mau-in':'mẫu in / file xuất'}[k]||k)+'. Có cần test ở đó không?',noi[k].bang_chung);});
    y.forEach(function(x){if(x.kq==='thieu')them('BA / Dev','Chưa thấy cách xử lý cho ý này của khách'+(x.so?' (ý '+x.so+')':'')+'.',x.chu.split('\n')[0]);});
    ['Tóm tắt yêu cầu','Trả lời khách','Hướng dẫn sử dụng'].forEach(function(ten){var trong=false,n=0;(phan[ten]||'').split('\n').forEach(function(d){var s=d.trim();if(!s)return;if(co('muc_hoi',s))trong=true;
        else if(trong&&(/^\d+[.)]\s/.test(s)||/^-\s/.test(s))&&n<4){if(!/->|→|=>/.test(s)){them('Trường',boDau(s).slice(0,220),s);n++;}}else if(trong&&s.length<60&&!/^[-\d]/.test(s))trong=false;});});
    if(!co('du_lieu',['DEV','BA','KH','GIAI_PHAP'].map(function(k){return nhom[k];}).join('\n'))&&ra.some(function(x){return co('can_ho_so',x.noi_dung);}))them('Dev','Case chưa ghi hồ sơ / kỳ dữ liệu nào để test. Dev đã thử với dữ liệu nào?');
    return o;}
  function phanTich(text,dm){var phan=tachPhan(text),nhom=theoNhom(phan),menu=timMenu(nhom,dm||[]),ban=phienBan(phan),noi=noiTest(nhom,menu,ban&&/v\d+\./.test(ban)?ban:''),r=rutMuc(phan,menu,noi),cho=sanSang(phan),khach=!!cho&&cho.indexOf('chờ khách')>=0;
    if(khach){r[0]=[];r[1]=[];}var y=yKhach(phan).map(function(x){var k=phuY(x,r[0],r[2],nhom);return Object.assign({},x,{kq:k[0],vi:k[1]});}),dl=(['DEV','BA','GIAI_PHAP'].map(function(k){return nhom[k];}).join('\n').match(R.du_lieu.g)||[]).map(function(x){return x.trim();});
    return {menu:menu,noi_test:noi,ban_sua:ban,chua_test_duoc:cho,dau_ra:r[0],thao_tac:r[1],bo_qua:r[2],y_kh:y,du_lieu:dl.filter(function(x,i){return dl.indexOf(x)===i;}).slice(0,4),cau_hoi:khach?[]:cauHoi(phan,nhom,noi,r[0],r[2],y)};}
  function kiemMuc(m,tc){var o=[],nd=String(m.noi_dung||'').trim(),ng=m.nguon&&typeof m.nguon==='object'?m.nguon:{},tr=ng.trich||'';if(ng.tu==='kb'||ng.tu==='nguoi-test')return o;if(!tr)o.push(['G1','không có câu trích trong case']);else if(tc.indexOf(chuan(tr))<0)o.push(['G1','câu trích không có trong case']);
    if(m.nhom==='check'){if(co('mong_muon',nd))o.push(['G5','chép yêu cầu, chưa phải kết quả nhìn thấy được']);else if(co('mo_ho',nd))o.push(['G5','quá chung, không biết phải thấy gì']);else if(!co('quan_sat',nd)&&!/^Có\s/.test(nd))o.push(['G5','không nói rõ phải thấy gì']);
      if(nd.replace(/\([^)]*\)/g,'').indexOf(';')>=0)o.push(['G5','gộp nhiều kết quả, tách mỗi mục một kết quả']);}
    var la=(nd.match(/[“"][^”"]{3,}[”"]/g)||[]).map(function(x){return x.slice(1,-1);}).filter(function(c){return tc.indexOf(strip(chuan(c),' :.'))<0;});
    if(la.length)o.push(['G6','chữ không có trong case: '+la.join('; ')]);else if(co('chu_code',nd))o.push(['G6','chỉ kiểm chữ có trên màn hình']);return o;}
  function kiemPlan(plan,text,ban,dm,pt){pt=pt||phanTich(text,dm);var ra=[],muc=plan.cac_muc||[],kiem=muc.filter(function(m){return m.nhom==='check'||m.nhom==='reg';}),loi=function(c,s,so,md){ra.push({cong:c,muc:md||'nang',so:so||0,loi:s});};
    if(pt.chua_test_duoc)loi('G0',pt.chua_test_duoc);var tc=chuan(boAnh(text));
    muc.forEach(function(m,i){if(m.nhom==='check'||m.nhom==='reg')kiemMuc(m,tc).forEach(function(x){loi(x[0],x[1],i+1);});var mm=String(m.noi_dung||'').match(/^(?:mở|vào) menu\s+(.+?)\.?$/iu);
      if(mm&&!(m.nguon&&m.nguon.tu)){var k=kd(mm[1]);if(pt.menu.some(function(x){return x.vai_tro==='tham-chieu'&&k.startsWith(kd(x.menu));}))loi('G3','menu này case chỉ nhắc để so sánh',i+1);
        else if(pt.menu.length&&k.indexOf('/')>=0&&!pt.menu.some(function(x){var q=kd(x.menu);return k.startsWith(q)||q.startsWith(k);}))loi('G3','menu không có trong case',i+1);}});
    if(!kiem.length)loi('G2','chưa có mục kiểm nào');else{var th=Object.keys(pt.noi_test).filter(function(k){return pt.noi_test[k].chac&&!pt.noi_test[k].qua_file&&!kiem.some(function(m){return m.noi===k;});}).sort();if(th.length)loi('G2','case có bằng chứng ở '+th.join(', ')+' nhưng bảng không có mục nào');}
    var km=kiem.map(function(m){return {noi_dung:m.noi_dung||'',ten_cum:m.ten_cum||'',nguon:m.nguon&&m.nguon.trich?m.nguon:{trich:''}};});
    pt.y_kh.forEach(function(y){if(y.kq==='bo')return;var kq=y.so?phuY(y,km,pt.bo_qua,{GIAI_PHAP:''})[0]:y.kq;if(kq==='thieu')loi('G4','ý '+(y.so?y.so+' ':'')+'của khách chưa có mục kiểm: '+y.chu.split('\n')[0].slice(0,120),0,y.so?'nang':'nhac');});
    if(kiem.length&&!kiem.some(function(m){return m.nhom==='reg'||m.kieu==='doi-chung'||m.kieu==='khong-doi';}))loi('G7','chưa có mục đối chứng / không đổi',0,'nhac');
    if(banDu(ban,pt.ban_sua)===false)loi('G8','bản test '+ban+' cũ hơn bản sửa '+pt.ban_sua);return ra;}
  return {nap:nap,phanTich:phanTich,kiemPlan:kiemPlan,kiemMuc:kiemMuc,chuan:chuan,banDu:banDu,catDm:catDm,kd:kd,tachPhan:tachPhan,ten:function(c){return (D.CONG||{})[c]||c;}};
})();
if(typeof module!=='undefined')module.exports=PLAN;
