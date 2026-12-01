export function grooveDistances(alpha,width,height) {
  const count=width*height;
  const field=new Float32Array(count);
  const diagonal=Math.SQRT2;
  for(let i=0;i<count;i++)field[i]=alpha[i]>=128?Math.max(width,height):0;
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const i=y*width+x;
    if(!field[i])continue;
    let v=field[i];
    if(x>0)v=Math.min(v,field[i-1]+1);else v=Math.min(v,1);
    if(y>0){
      v=Math.min(v,field[i-width]+1);
      if(x>0)v=Math.min(v,field[i-width-1]+diagonal);
      if(x+1<width)v=Math.min(v,field[i-width+1]+diagonal);
    }else v=Math.min(v,1);
    field[i]=v;
  }
  for(let y=height-1;y>=0;y--)for(let x=width-1;x>=0;x--){
    const i=y*width+x;
    if(!field[i])continue;
    let v=field[i];
    if(x+1<width)v=Math.min(v,field[i+1]+1);else v=Math.min(v,1);
    if(y+1<height){
      v=Math.min(v,field[i+width]+1);
      if(x>0)v=Math.min(v,field[i+width-1]+diagonal);
      if(x+1<width)v=Math.min(v,field[i+width+1]+diagonal);
    }else v=Math.min(v,1);
    field[i]=v;
  }
  return field;
}

function localRadii(distance,width,height) {
  const r=new Float32Array(distance);
  const step=.45,diagonal=step*Math.SQRT2;
  for(let pass=0;pass<2;pass++){
    for(let y=0;y<height;y++)for(let x=0;x<width;x++){
      const i=y*width+x;
      if(!distance[i])continue;
      let v=r[i];
      if(x>0)v=Math.max(v,r[i-1]-step);
      if(y>0){
        v=Math.max(v,r[i-width]-step);
        if(x>0)v=Math.max(v,r[i-width-1]-diagonal);
        if(x+1<width)v=Math.max(v,r[i-width+1]-diagonal);
      }
      r[i]=v;
    }
    for(let y=height-1;y>=0;y--)for(let x=width-1;x>=0;x--){
      const i=y*width+x;
      if(!distance[i])continue;
      let v=r[i];
      if(x+1<width)v=Math.max(v,r[i+1]-step);
      if(y+1<height){
        v=Math.max(v,r[i+width]-step);
        if(x>0)v=Math.max(v,r[i+width-1]-diagonal);
        if(x+1<width)v=Math.max(v,r[i+width+1]-diagonal);
      }
      r[i]=v;
    }
  }
  return r;
}

export function reliefPixels(alpha,width,height,radius=2) {
  const distance=grooveDistances(alpha,width,height);
  const radii=localRadii(distance,width,height);
  const data=new Uint8Array(width*height*4);
  for(let i=0;i<distance.length;i++){
    const coverage=alpha[i]/255;
    const d=Math.max(0,distance[i]-.5);
    const half=Math.max(.5,radii[i]-.5);
    const u=Math.min(1,d/half);
    const amplitude=Math.min(1,.10*half/radius);
    const profile=u*u*(3-2*u);
    const depth=coverage*(d>0?amplitude*profile:.012*coverage);
    const value=Math.round(depth*65535);
    data[4*i]=value>>8;
    data[4*i+1]=value&255;
    data[4*i+2]=alpha[i];
    data[4*i+3]=255;
  }
  return data;
}


export function detailWindow(frame,width,height,tilt,zoom,pan) {
  if(zoom<2||width<=0||height<=0)return null;
  const c=Math.cos(tilt*Math.PI/180);
  const aspect=width/height;
  const fit=Math.max(frame[0]/aspect,frame[1]*c)*1.12;
  const scale=fit/zoom;
  const span=[scale*aspect,scale/c];
  const center=[frame[0]*.5+pan[0],frame[1]*.5+pan[1]];
  const pad=Math.max(.035,Math.max(...span)*.22);
  const start=span.map((v,i)=>Math.max(0,center[i]-v*.5-pad));
  const end=span.map((v,i)=>Math.min(frame[i],center[i]+v*.5+pad));
  const size=end.map((v,i)=>v-start[i]);
  if(size.some(v=>v<=0))return null;
  return {start,size};
}
