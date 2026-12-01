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
    const amplitude=Math.min(1,.28*Math.pow(half/radius,.68));
    const profile=u*u*(3-2*u);
    const depth=coverage*(d>0?amplitude*profile:.035*coverage);
    const value=Math.round(depth*65535);
    data[4*i]=value>>8;
    data[4*i+1]=value&255;
    data[4*i+2]=alpha[i];
    data[4*i+3]=255;
  }
  return data;
}
