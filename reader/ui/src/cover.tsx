// Small, local print motifs distinguish papers without inventing publication covers.
import {prints as palettes,spine,shine} from '../illustration.tokens.json'
export function Cover({index,book}:{index:number;book:boolean}){
 const [bg,fg,accent]=palettes[index%palettes.length]
 const repeat=(n:number)=>Array.from({length:n},(_,i)=>i)
 return <svg className="cover" viewBox="0 0 76 96" aria-hidden>
  <rect width="76" height="96" fill={bg}/>
  <g stroke={fg} fill="none" strokeWidth=".95">
   {book?repeat(14).map(i=><path key={i} d={'M-10 '+(35+i*4)+'Q23 '+(-6+i*4)+' 41 '+(32+i*4)+'T98 '+(22+i*4)}/>):[
    repeat(21).map(i=><ellipse key={i} cx={38} cy={47} rx={14} ry={39} transform={'rotate('+i*8+' 38 47)'}/>),
    repeat(14).map(i=><path key={i} d={'M'+(-4+i*6)+' 0v27q0 14 -13 22t-13 25v22'}/>),
    repeat(14).map(i=><ellipse key={i} cx={37} cy={15+i*5} rx={10+Math.sin(i/14*Math.PI)*22} ry={11}/>),
    repeat(21).map(i=><path key={i} d={'M-5 '+(i*4)+'Q34 '+(4+i*7)+' 48 '+(37+i*2)+'T82 '+(i*5)}/>),
    repeat(12).map(i=><rect key={i} x={i*2} y={11+i*2} width={77-i*4} height={77-i*4} transform={'rotate('+i*7+' 38 48)'}/>),
    repeat(13).map(i=><circle key={i} cx={18+i*2.8} cy={40+i} r={12+i*2}/>)
   ][index%6]}
  </g>
  <circle cx={book?53:38} cy={book?22:48} r={book?10:6} fill={accent}/>
  <path fill={spine} opacity=".12" d="M0 0h5v96H0z"/><path stroke={shine} opacity=".18" d="M6 0v96"/>
 </svg>
}
