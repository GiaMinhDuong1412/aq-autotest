/* Kiểm kịch bản theo chuẩn K1–K10 (web/kich-ban.js) và in bảng thống kê theo phân hệ.
     node tools/kiem_kich_ban.js <file.json | thư mục scenarios> [--menu <file.json có mảng menu | thư mục releaseItems>] [--phan-he QLHT] [--chi-tiet]
     node tools/kiem_kich_ban.js <bản soạn lại> --ghep <thư mục scenarios đang có> [--ra <file nháp.json>]      ghép thử, không ghi gì vào dữ liệu */
var fs=require('fs'),path=require('path'),K=require('../web/kich-ban.js'),a=process.argv.slice(2);
function co(t){var i=a.indexOf(t);return i<0?null:a[i+1];}
function doc(p,khoa){if(fs.statSync(p).isDirectory())return fs.readdirSync(p).filter(function(f){return /\.json$/.test(f);}).map(function(f){return Object.assign({id:f.slice(0,-5)},JSON.parse(fs.readFileSync(path.join(p,f),'utf8')));});
  var j=JSON.parse(fs.readFileSync(p,'utf8'));return Array.isArray(j)?j:j[khoa]||[];}
var ds=doc(a[0],'scenarios'),ph=co('--phan-he'),mp=co('--menu'),items=mp?doc(mp,'items').map(function(x){return typeof x==='string'?{menu:x}:x;}):[];
var cat=JSON.parse(fs.readFileSync(path.join(__dirname,'../web/edusoft-catalog.json'),'utf8')).menus.map(function(m){return m.path;});
var menus=K.tapMenu(cat,items.map(function(x){return x.menu;}),items.map(function(x){return x.menuRaw;}));
if(co('--ghep')){var g=K.ghep(ds,doc(co('--ghep'),'scenarios'));if(ph)g=g.filter(function(x){return x.kq.module===ph;});
  g.filter(function(x){return x.doiMa||!x.cu||x.giuBuoc;}).forEach(function(x){console.log((x.cu?(x.doiMa?x.maFile+' trong file → '+x.ma+' đang có':x.ma):x.ma+' (mới)')+(x.giuBuoc?' · giữ bước cũ vì có lệnh tự động':'')+' · '+x.kq.menu);});
  console.log(g.length+' kịch bản: '+g.filter(function(x){return x.cu;}).length+' có sẵn, '+g.filter(function(x){return !x.cu;}).length+' mới');
  if(co('--ra'))fs.writeFileSync(co('--ra'),JSON.stringify({scenarios:g.map(function(x){return x.kq;})},null,1));ds=g.map(function(x){return x.kq;});}
var t=K.thongKe(ds,menus,items),ma=Object.keys(K.LOI),tong={so:0,sach:0,loi:{},mt:0,cg:0};
console.log(['Phân hệ'.padEnd(15),'  Số',' Đạt'].concat(ma.map(function(m){return m.padStart(4);}),items.length?[' Menu chưa có KB',' KB chưa gắn']:[]).join(''));
t.ds.forEach(function(o){if(ph&&o.module!==ph)return;tong.so+=o.so;tong.sach+=o.sach;tong.mt+=o.menuTrong.length;tong.cg+=o.chuaGan.length;ma.forEach(function(m){tong.loi[m]=(tong.loi[m]||0)+(o.loi[m]||0);});
  console.log([(o.product+' '+o.module).padEnd(15),String(o.so).padStart(4),String(o.sach).padStart(4)].concat(ma.map(function(m){return String(o.loi[m]||'·').padStart(4);}),items.length?[String(o.menuTrong.length).padStart(16),String(o.chuaGan.length).padStart(12)]:[]).join(''));});
console.log(['Tổng'.padEnd(15),String(tong.so).padStart(4),String(tong.sach).padStart(4)].concat(ma.map(function(m){return String(tong.loi[m]||'·').padStart(4);}),items.length?[String(tong.mt).padStart(16),String(tong.cg).padStart(12)]:[]).join(''));
if(a.indexOf('--chi-tiet')>=0)Object.keys(t.chiTiet).filter(function(k){return !ph||k.indexOf(':'+ph+'-')>0;}).sort().forEach(function(k){console.log('\n'+k);t.chiTiet[k].forEach(function(x){console.log('  '+x.ma+' '+x.chu);});});
if(items.length&&a.indexOf('--chi-tiet')>=0)t.ds.forEach(function(o){if(o.menuTrong.length)console.log('\nMenu chưa có kịch bản '+o.module+':\n  '+o.menuTrong.join('\n  '));if(o.chuaGan.length)console.log('\nChưa gắn menu '+o.module+': '+o.chuaGan.join(', '));});
