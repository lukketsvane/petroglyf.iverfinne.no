export function grooveDistances(alpha,width,height) {
  const field=new Float32Array(width*height);
  for(let y=0;y<height;y++){
    const row=y*width;
    let nearest=-1;
    for(let x=0;x<width;x++){
      if(alpha[row+x]<128)nearest=x;
      field[row+x]=x-nearest;
    }
    nearest=width;
    for(let x=width-1;x>=0;x--){
      if(alpha[row+x]<128)nearest=x;
      const d=Math.min(field[row+x],nearest-x);
      field[row+x]=d*d;
    }
  }
  const n=height+2;
  const costs=new Float64Array(n);
  const sites=new Int32Array(n);
  const breaks=new Float64Array(n+1);
  for(let x=0;x<width;x++){
    for(let y=0;y<height;y++)costs[y+1]=field[y*width+x];
    let k=0;
    sites[0]=0;
    breaks[0]=-Infinity;breaks[1]=Infinity;
    for(let q=1;q<n;q++){
      let v=sites[k];
      let cut=((costs[q]+q*q)-(costs[v]+v*v))/(2*(q-v));
      while(cut<=breaks[k]){
        v=sites[--k];
        cut=((costs[q]+q*q)-(costs[v]+v*v))/(2*(q-v));
      }
      sites[++k]=q;breaks[k]=cut;breaks[k+1]=Infinity;
    }
    k=0;
    for(let y=0;y<height;y++){
      const q=y+1;
      while(breaks[k+1]<q)k++;
      const v=sites[k];
      field[y*width+x]=Math.sqrt((q-v)*(q-v)+costs[v]);
    }
  }
  return field;
}

export function reliefPadding(radius){
  return Math.ceil((10*radius+.5)*(1+1/.45)+2);
}

function localRadii(distance,width,height,limit) {
  const r=new Float32Array(distance.length);
  for(let i=0;i<distance.length;i++)r[i]=Math.min(distance[i],limit);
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
  const radii=localRadii(distance,width,height,10*radius+.5);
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


export function cameraProjection(frame,width,height,tilt,yaw=0,zoom=1) {
  const c=Math.cos(tilt*Math.PI/180);
  const a=yaw*Math.PI/180;
  const x=Math.cos(a),y=Math.sin(a);
  const w=Math.abs(x)*frame[0]+Math.abs(y)*frame[1];
  const h=Math.abs(y)*frame[0]+Math.abs(x)*frame[1];
  const scale=Math.max(w*height/width,h*c)*1.12/zoom;
  const unit=scale/height;
  return {scale,c,x,y,offset(dx,dy){
    return [unit*(x*dx-y*dy/c),unit*(y*dx+x*dy/c)];
  }};
}

export function detailBlendEdges(frame,start,size) {
  const epsilon=1e-6;
  return [Number(start[0]>epsilon),Number(start[1]>epsilon),
    Number(start[0]+size[0]<frame[0]-epsilon),Number(start[1]+size[1]<frame[1]-epsilon)];
}

export function detailWindow(frame,width,height,tilt,zoom,pan,yaw=0) {
  if(zoom<2||width<=0||height<=0)return null;
  const projection=cameraProjection(frame,width,height,tilt,yaw,zoom);
  const {scale,c,x,y}=projection;
  const horizontal=scale*width/height,vertical=scale/c;
  const span=[Math.abs(x)*horizontal+Math.abs(y)*vertical,Math.abs(y)*horizontal+Math.abs(x)*vertical];
  const center=[frame[0]*.5+pan[0],frame[1]*.5+pan[1]];
  const pad=Math.max(.035,Math.max(...span)*.22);
  const start=span.map((v,i)=>Math.max(0,center[i]-v*.5-pad));
  const end=span.map((v,i)=>Math.min(frame[i],center[i]+v*.5+pad));
  const size=end.map((v,i)=>v-start[i]);
  if(size.some(v=>v<=0))return null;
  return {start,size};
}
