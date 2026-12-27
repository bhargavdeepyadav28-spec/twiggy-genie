// Classifies every dish's presentation image. Run: node tools/image_audit.js dishes.json (rows: [name,cuisine,category,veg])
const fs=require('fs'),s=fs.readFileSync('frontend/app.js','utf8').replace(/\r/g,'');
const a=s.indexOf('  const CUISINE_IMAGES'),a2=s.indexOf('\n  };',a)+5,b=s.indexOf('  function imageForCategory'),c=s.indexOf('\n  }\n',s.indexOf('  function dishImage'))+5;
const dishImage=new Function(s.slice(a,a2)+s.slice(b,c)+'return dishImage')();
const word={biryani:/biryani/i,idli:/\bidlis?\b/i,dosa:/\bdosas?\b/i,pizza:/pizza/i,burger:/burger/i,momos:/momo/i,noodles:/noodle|chowmein/i,parotta:/parotta|paratha/i,kebabs:/kebab|tikka/i,rolls:/\b(roll|wrap)s?\b/i,healthy:/salad/i,chaat:/\bchaat\b|\bpuri\b/i,desserts:/jamun/i,seafood:/prawn|fish|crab/i};
const count={},rows=[['name','category','image','status']];
for(const [name,cuisine,category] of JSON.parse(fs.readFileSync(process.argv[2]))){
  const img=dishImage(name,cuisine,category),file=img.startsWith('data:')?'labelled-tile':img.split('/').pop().split('.')[0];
  const hit=Object.entries(word).find(([,r])=>r.test(name));
  const status=file==='labelled-tile'||img.endsWith('.svg')?'illustration':word[file]&&word[file].test(name)?'name-matched':hit?'uncertain':'representative';
  count[status]=(count[status]||0)+1;rows.push([name,category,file,status]);
}
fs.writeFileSync('reports/image_audit.csv',rows.map(r=>r.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(',')).join('\n'));
console.log(JSON.stringify({total:rows.length-1,...count}));
