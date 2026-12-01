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

export function reliefPixels(alpha,width,height,radius=2) {
  const distance=grooveDistances(alpha,width,height);
  const data=new Uint8Array(width*height*4);
  for(let i=0;i<distance.length;i++){
    const d=distance[i];
    const coverage=alpha[i]/255;
    const depth=d>0?(1-Math.exp(-Math.max(0,d-.2)/radius))*coverage:0;
    const value=Math.round(depth*65535);
    data[4*i]=value>>8;
    data[4*i+1]=value&255;
    data[4*i+2]=alpha[i];
    data[4*i+3]=255;
  }
  return data;
}
