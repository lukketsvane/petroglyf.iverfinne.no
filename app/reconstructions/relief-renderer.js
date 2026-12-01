import {cameraProjection,detailBlendEdges,reliefPadding,reliefPixels} from './relief-model.mjs';

const vertex=`
attribute vec2 position;
varying vec2 screen;
void main(){screen=position*.5+.5;gl_Position=vec4(position,0.,1.);}
`;

const fragment=`
precision highp float;
varying vec2 screen;
uniform sampler2D field;
uniform sampler2D detailField;
uniform vec2 detailOrigin;
uniform vec2 detailSize;
uniform vec4 detailEdges;
uniform sampler2D stoneColor;
uniform sampler2D stoneShape;
uniform vec2 frame;
uniform vec2 origin;
uniform float modelScale;
uniform vec2 center;
uniform vec2 screenSize;
uniform float scale;
uniform float tilt;
uniform float yaw;
uniform float azimuth;
uniform float elevation;
uniform float depth;
uniform float maxDepth;

float hash(vec2 p){
  p=fract(p*vec2(123.34,456.21));
  p+=dot(p,p+45.32);
  return fract(p.x*p.y);
}
float noise(vec2 p){
  vec2 i=floor(p),f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);
}
vec2 stoneUV(vec2 p){
  return (origin+p*modelScale)*.82+vec2(.17,.31);
}
vec2 stoneNormal(vec2 uv){
  vec2 n=texture2D(stoneShape,uv).rg*2.-1.;
  n*=1.-2.*mod(floor(uv),2.);
  return vec2(n.x,-n.y);
}
vec3 sampleField(vec2 p){
  vec2 uv=p/frame;
  if(uv.x<0.||uv.y<0.||uv.x>1.||uv.y>1.)return vec3(0.);
  vec3 coarse=texture2D(field,uv).rgb;
  if(detailSize.x>0.&&detailSize.y>0.){
    vec2 tile=(p-detailOrigin)/detailSize;
    if(tile.x>=0.&&tile.y>=0.&&tile.x<=1.&&tile.y<=1.){
      vec4 margin=mix(vec4(1.),vec4(tile,1.-tile),detailEdges);
      float blend=smoothstep(0.,.09,min(min(margin.x,margin.y),min(margin.z,margin.w)));
      return mix(coarse,texture2D(detailField,tile).rgb,blend);
    }
  }
  return coarse;
}
float profile(vec3 t){
  return (t.r*65280.+t.g*255.)/65535.;
}
float heightAt(vec2 p){
  vec2 world=origin+p*modelScale;
  vec2 uv=stoneUV(p);
  float surface=(texture2D(stoneShape,uv).b-.5)*.016+(noise(world*6.8)-.5)*.0024;
  float d=profile(sampleField(p));
  float peck=1.;
  if(d>0.){
    float grain=texture2D(stoneShape,uv*3.1+vec2(.37,.81)).b;
    peck=.94+.08*grain+.06*noise(world*710.);
  }
  return surface/modelScale-depth*maxDepth*d*peck;
}
vec2 intersectSurface(vec2 base,vec2 ray){
  if(length(ray)<.001)return base;
  float upper=.011/modelScale;
  float lower=(-.011-depth*.0038)/modelScale;
  float stepSize=(upper-lower)/24.;
  float top=upper;
  for(int i=1;i<=24;i++){
    float z=top-stepSize*float(i);
    if(heightAt(base+ray*z)>=z){
      lower=z;
      upper=z+stepSize;
      break;
    }
  }
  for(int i=0;i<5;i++){
    float z=(upper+lower)*.5;
    if(heightAt(base+ray*z)>=z)lower=z;
    else upper=z;
  }
  return base+ray*((upper+lower)*.5);
}
void main(){
  float c=cos(tilt),s=sin(tilt);
  float aspect=screenSize.x/screenSize.y;
  vec2 q=vec2((screen.x-.5)*aspect,(.5-screen.y))*scale;
  vec2 right=vec2(cos(yaw),sin(yaw));
  vec2 forward=vec2(-right.y,right.x);
  vec2 base=center+right*q.x+forward*(q.y/c);
  vec2 p=intersectSurface(base,forward*(s/c));
  float h=heightAt(p);
  float eps=max(.00027/modelScale,min(.0012/modelScale,scale/screenSize.y*.48));
  float dx=(heightAt(p+vec2(eps,0))-heightAt(p-vec2(eps,0)))/(2.*eps);
  float dy=(heightAt(p+vec2(0,eps))-heightAt(p-vec2(0,eps)))/(2.*eps);
  vec2 uv=stoneUV(p);
  vec3 fieldValue=sampleField(p);
  float d=profile(fieldValue);
  float cut=fieldValue.b;
  vec2 micro=stoneNormal(uv);
  float footprint=scale*modelScale/screenSize.y;
  float overview=smoothstep(.00055,.00165,footprint);
  float detail=clamp(.00085/footprint,.12,1.)*(1.-.55*overview);
  vec2 floorGrain=stoneNormal(uv*3.1+vec2(.37,.81));
  float closeDetail=1.-smoothstep(.00028,.0012,footprint);
  vec2 highGrain=stoneNormal(uv*4.7+vec2(.21,.53));
  vec2 bump=(mix(micro*.38,floorGrain*.34,cut*.58)+highGrain*.22*closeDetail)*detail;
  vec3 n=normalize(vec3(-dx+bump.x,-dy+bump.y,1.));
  vec3 light=vec3(cos(azimuth)*cos(elevation),sin(azimuth)*cos(elevation),sin(elevation));
  float shade=max(0.,dot(n,light));
  float shadow=1.;
  for(int i=0;i<7;i++){
    float stepSize=.00075*pow(1.68,float(i))/modelScale;
    float block=heightAt(p+light.xy*stepSize)-h-light.z*stepSize;
    float penumbra=.00014/modelScale+stepSize*.035;
    shadow=min(shadow,1.-.84*smoothstep(0.,penumbra,block));
  }
  vec3 srgb=texture2D(stoneColor,uv,overview*2.).rgb;
  vec3 fineColor=texture2D(stoneColor,uv*4.7+vec2(.21,.53)).rgb;
  float fineLuma=dot(fineColor,vec3(.2126,.7152,.0722));
  srgb*=mix(1.,.62+fineLuma*.86,closeDetail*.85);
  float luminance=dot(srgb,vec3(.2126,.7152,.0722));
  srgb=mix(srgb,vec3(luminance),.22);
  vec3 rock=pow(max(srgb,vec3(.001)),vec3(2.2));
  vec3 fresh=mix(rock,vec3(dot(rock,vec3(.2126,.7152,.0722))),.25)*1.17;
  rock=mix(rock,fresh,cut*.58*(1.-.7*overview));
  float cavity=smoothstep(0.,.55,d);
  vec2 pixelX=right*scale/screenSize.y;
  vec2 pixelY=forward*scale/(screenSize.y*c);
  float coverage=.4*cut;
  coverage+=.15*sampleField(p+(pixelX+pixelY)*.36).b;
  coverage+=.15*sampleField(p+(-pixelX+pixelY)*.36).b;
  coverage+=.15*sampleField(p+(pixelX-pixelY)*.36).b;
  coverage+=.15*sampleField(p-(pixelX+pixelY)*.36).b;
  float microOcclusion=1.-coverage*mix(.08,.78,overview);
  float ambient=(.28+.34*max(0.,n.z))*(1.-.30*cavity)*microOcclusion;
  vec3 rgb=rock*(ambient*vec3(.86,.94,1.04)+shade*shadow*microOcclusion*1.65*vec3(1.08,1.01,.90));
  vec3 view=vec3(-forward*s,c);
  vec3 halfway=normalize(light+view);
  rgb+=vec3(.018)*pow(max(dot(n,halfway),0.),8.)*shadow*shade*(1.-cut*.35);
  gl_FragColor=vec4(pow(clamp(rgb,0.,1.),vec3(1./2.2)),1.);
}
`;

function shader(gl,type,source){
  const shader=gl.createShader(type);
  gl.shaderSource(shader,source);
  gl.compileShader(shader);
  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)){const message=gl.getShaderInfoLog(shader);gl.deleteShader(shader);throw Error(message);}
  return shader;
}

let materialPromise;
function loadMaterial(){
  if(!materialPromise){
    const load=async path=>{const img=new Image();img.src=path;await img.decode();return img;};
    materialPromise=Promise.all([
      load('/relief-material/rock-01-color.webp'),
      load('/relief-material/rock-01-surface.webp')
    ]).catch(error=>{materialPromise=null;throw error;});
  }
  return materialPromise;
}

export function createReliefRenderer(canvas){
  const gl=canvas.getContext('webgl',{alpha:false,antialias:false,preserveDrawingBuffer:true});
  if(!gl)throw Error('WebGL is unavailable');
  const program=gl.createProgram();
  const vs=shader(gl,gl.VERTEX_SHADER,vertex),fs=shader(gl,gl.FRAGMENT_SHADER,fragment);
  gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);
  gl.deleteShader(vs);gl.deleteShader(fs);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const buffer=gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);
  const position=gl.getAttribLocation(program,'position');
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position,2,gl.FLOAT,false,0,0);
  const texture=gl.createTexture(),color=gl.createTexture(),shape=gl.createTexture(),detailTexture=gl.createTexture();
  gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL,gl.NONE);
  gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,texture);
  for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE);
  for(const key of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,key,gl.LINEAR);
  gl.activeTexture(gl.TEXTURE3);gl.bindTexture(gl.TEXTURE_2D,detailTexture);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(4));
  for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE);
  for(const key of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,key,gl.LINEAR);
  const uniforms=Object.fromEntries(['field','detailField','detailOrigin','detailSize','detailEdges','stoneColor','stoneShape','frame','origin','modelScale','center','screenSize','scale','tilt','yaw','azimuth','elevation','depth','maxDepth'].map(n=>[n,gl.getUniformLocation(program,n)]));
  gl.uniform1i(uniforms.field,0);gl.uniform1i(uniforms.stoneColor,1);gl.uniform1i(uniforms.stoneShape,2);gl.uniform1i(uniforms.detailField,3);gl.uniform2f(uniforms.detailSize,0,0);
  let model=null,materialReady=false;
  function uploadStone(unit,tex,img,mipmap){
    gl.activeTexture(unit);gl.bindTexture(gl.TEXTURE_2D,tex);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,img);
    for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.MIRRORED_REPEAT);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,mipmap?gl.LINEAR_MIPMAP_LINEAR:gl.LINEAR);
    if(mipmap)gl.generateMipmap(gl.TEXTURE_2D);
  }
  return {
    setModel(m){
      model=m;gl.uniform2f(uniforms.detailSize,0,0);
      if(!materialReady){
        uploadStone(gl.TEXTURE1,color,m.material[0],true);
        uploadStone(gl.TEXTURE2,shape,m.material[1],false);
        materialReady=true;
      }
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,m.width,m.height,0,gl.RGBA,gl.UNSIGNED_BYTE,m.data);
      gl.uniform2f(uniforms.frame,m.frame[0],m.frame[1]);
      gl.uniform2f(uniforms.origin,m.origin[0],m.origin[1]);gl.uniform1f(uniforms.modelScale,m.modelScale);
      gl.uniform1f(uniforms.maxDepth,.0034/m.modelScale);
    },
    setDetail(tile){
      if(!tile){gl.uniform2f(uniforms.detailSize,0,0);return;}
      gl.activeTexture(gl.TEXTURE3);gl.bindTexture(gl.TEXTURE_2D,detailTexture);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,tile.width,tile.height,0,gl.RGBA,gl.UNSIGNED_BYTE,tile.data);
      gl.uniform2f(uniforms.detailOrigin,...tile.start);
      gl.uniform2f(uniforms.detailSize,...tile.size);
      gl.uniform4f(uniforms.detailEdges,...detailBlendEdges(model.frame,tile.start,tile.size));
    },
    draw({angle,tilt,yaw=0,elevation,depth,zoom,pan}){
      if(gl.isContextLost()||!model||!canvas.clientWidth||!canvas.clientHeight)return false;
      const dpr=Math.min(window.devicePixelRatio||1,1.5);
      const w=Math.max(1,Math.round(canvas.clientWidth*dpr)),h=Math.max(1,Math.round(canvas.clientHeight*dpr));
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      gl.viewport(0,0,w,h);gl.uniform2f(uniforms.screenSize,w,h);
      const t=tilt*Math.PI/180;
      const projection=cameraProjection(model.frame,w,h,tilt,yaw,zoom);
      gl.uniform2f(uniforms.center,model.frame[0]*.5+pan[0],model.frame[1]*.5+pan[1]);
      gl.uniform1f(uniforms.scale,projection.scale);
      gl.uniform1f(uniforms.tilt,t);gl.uniform1f(uniforms.yaw,yaw*Math.PI/180);gl.uniform1f(uniforms.azimuth,angle*Math.PI/180);
      gl.uniform1f(uniforms.elevation,elevation*Math.PI/180);
      gl.uniform1f(uniforms.depth,depth);
      gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
      return true;
    },
    dispose(){gl.deleteTexture(texture);gl.deleteTexture(color);gl.deleteTexture(shape);gl.deleteTexture(detailTexture);gl.deleteBuffer(buffer);gl.deleteProgram(program);}
  };
}

async function rasterRelief(markup,viewBox,nativeMax,maxPixels,maxScale,bounds){
  const [x,y,w,h]=viewBox.trim().split(/[ ,]+/).map(Number);
  const cropMax=Math.max(w,h);
  let density=Math.min(maxScale,maxPixels/cropMax);
  if(bounds){
    const nativeHalo=reliefPadding(Math.max(.65,nativeMax/1800*1.7));
    density=Math.min(density,4096/(cropMax+2*nativeHalo));
  }
  const width=Math.max(2,Math.round(w*density)),height=Math.max(2,Math.round(h*density));
  const radius=Math.max(.65,nativeMax*density/1800*1.7);
  let left=0,right=0,top=0,bottom=0;
  const unitX=w/width,unitY=h/height;
  if(bounds){
    const halo=reliefPadding(radius);
    left=Math.min(halo,Math.max(0,Math.ceil((x-bounds[0])/unitX)));
    right=Math.min(halo,Math.max(0,Math.ceil((bounds[0]+bounds[2]-x-w)/unitX)));
    top=Math.min(halo,Math.max(0,Math.ceil((y-bounds[1])/unitY)));
    bottom=Math.min(halo,Math.max(0,Math.ceil((bounds[1]+bounds[3]-y-h)/unitY)));
  }
  const rw=width+left+right,rh=height+top+bottom;
  const box=[x-left*unitX,y-top*unitY,rw*unitX,rh*unitY].join(' ');
  const source='<svg xmlns="http://www.w3.org/2000/svg" width="'+rw+'" height="'+rh+'" viewBox="'+box+'" preserveAspectRatio="none" fill="none">'+markup+'</svg>';
  const url=URL.createObjectURL(new Blob([source],{type:'image/svg+xml'}));
  try{
    const image=new Image();
    image.src=url;await image.decode();
    const raster=document.createElement('canvas');raster.width=rw;raster.height=rh;
    const context=raster.getContext('2d',{willReadFrequently:true});context.drawImage(image,0,0,rw,rh);
    const rgba=context.getImageData(0,0,rw,rh).data;
    const alpha=new Uint8Array(rw*rh);
    for(let i=0;i<alpha.length;i++)alpha[i]=rgba[4*i+3];
    const field=reliefPixels(alpha,rw,rh,radius);
    let data=field;
    if(left||right||top||bottom){
      data=new Uint8Array(width*height*4);
      for(let row=0;row<height;row++){
        const start=((row+top)*rw+left)*4;
        data.set(field.subarray(start,start+width*4),row*width*4);
      }
    }
    return {width,height,data,density};
  }finally{URL.revokeObjectURL(url);}
}

export async function buildReliefDetail(markup,model,window){
  const {start,size}=window;
  const [x,y]=model.viewOrigin;
  const m=model.cropMax;
  const box=[x+start[0]*m,y+start[1]*m,size[0]*m,size[1]*m].join(' ');
  const tile=await rasterRelief(markup,box,model.nativeMax,2048,16,[x,y,model.frame[0]*m,model.frame[1]*m]);
  return {...tile,start,size};
}

export async function buildReliefModel(markup,viewBox,sourceViewBox){
  const [x,y,w,h]=viewBox.trim().split(/[ ,]+/).map(Number);
  if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0)throw Error('Invalid relief frame');
  const [sx,sy,sw,sh]=sourceViewBox.trim().split(/[ ,]+/).map(Number);
  const nativeMax=Math.max(sw,sh),cropMax=Math.max(w,h);
  const [raster,material]=await Promise.all([rasterRelief(markup,viewBox,nativeMax,2048,3),loadMaterial()]);
  return {...raster,frame:[w/cropMax,h/cropMax],origin:[(x-sx)/nativeMax,(y-sy)/nativeMax],modelScale:cropMax/nativeMax,viewOrigin:[x,y],cropMax,nativeMax,material};
}
