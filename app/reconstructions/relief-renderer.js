import {reliefPixels} from './relief-model.mjs';

const vertex=`
attribute vec2 position;
varying vec2 screen;
void main(){screen=position*.5+.5;gl_Position=vec4(position,0.,1.);}
`;

const fragment=`
precision highp float;
varying vec2 screen;
uniform sampler2D field;
uniform vec2 frame;
uniform vec2 origin;
uniform float modelScale;
uniform vec2 center;
uniform vec2 screenSize;
uniform float scale;
uniform float tilt;
uniform float azimuth;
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
float stone(vec2 p){
  return .52*noise(p)+.28*noise(p*2.13+19.3)+.13*noise(p*4.37+8.1)+.07*noise(p*8.51-11.);
}
vec3 sampleField(vec2 p){
  vec2 uv=p/frame;
  if(uv.x<0.||uv.y<0.||uv.x>1.||uv.y>1.)return vec3(0.);
  return texture2D(field,uv).rgb;
}
float profile(vec2 p){
  vec3 t=sampleField(p);
  return (t.r*65280.+t.g*255.)/65535.;
}
float heightAt(vec2 p){
  float d=profile(p);
  vec2 world=origin+p*modelScale;
  float fine=noise(world*vec2(1780.,1780.));
  float coarse=stone(world*76.);
  float surface=((coarse-.5)*.00026+(fine-.5)*.00009)/modelScale;
  float peck=(noise(world*630.)-.5)*.13+(fine-.5)*.08;
  return surface-depth*maxDepth*d*(1.+peck);
}
void main(){
  float c=cos(tilt),s=sin(tilt);
  float aspect=screenSize.x/screenSize.y;
  vec2 q=vec2((screen.x-.5)*aspect,(.5-screen.y))*scale;
  vec2 base=center+vec2(q.x,q.y/c);
  vec2 p=base;
  for(int i=0;i<4;i++)p=base+vec2(0.,s/c*heightAt(p));
  float h=heightAt(p);
  float eps=max(.00016/modelScale,min(.00055/modelScale,scale/screenSize.y*.45));
  float dx=(heightAt(p+vec2(eps,0))-heightAt(p-vec2(eps,0)))/(2.*eps);
  float dy=(heightAt(p+vec2(0,eps))-heightAt(p-vec2(0,eps)))/(2.*eps);
  vec3 n=normalize(vec3(-dx,-dy,1.));
  vec3 light=normalize(vec3(cos(azimuth)*.91,sin(azimuth)*.91,.41));
  float shade=max(0.,dot(n,light));
  float shadow=1.;
  for(int i=1;i<=5;i++){
    float step=float(i)*.00145/modelScale;
    vec2 probe=p+light.xy*step;
    float block=heightAt(probe)-h-light.z*step;
    shadow=min(shadow,1.-.72*smoothstep(.00008/modelScale,.00045/modelScale,block));
  }
  float d=profile(p);
  vec2 world=origin+p*modelScale;
  float grain=stone(world*125.);
  float minerals=noise(world*vec2(890.,890.));
  float mottling=stone(world*7.5+vec2(4.,7.));
  vec3 rock=mix(vec3(.30,.307,.288),vec3(.46,.444,.399),mottling);
  rock*=.90+.20*grain+.10*(minerals-.5);
  float cut=sampleField(p).b;
  rock=mix(rock,rock*.86+vec3(.012,.012,.010),cut*.75);
  rock*=1.-.14*d;
  float hemi=.40+.16*n.z;
  vec3 rgb=rock*(hemi+shade*shadow*.95);
  vec3 view=normalize(vec3(0.,-s,c));
  vec3 halfway=normalize(light+view);
  rgb+=vec3(.055)*pow(max(dot(n,halfway),0.),24.)*shadow*(.4+.6*minerals);
  rgb=pow(max(rgb,vec3(0.)),vec3(.90));
  gl_FragColor=vec4(rgb,1.);
}
`;

function shader(gl,type,source){
  const shader=gl.createShader(type);
  gl.shaderSource(shader,source);
  gl.compileShader(shader);
  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)){const message=gl.getShaderInfoLog(shader);gl.deleteShader(shader);throw Error(message);}
  return shader;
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
  const texture=gl.createTexture();
  gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,texture);
  for(const key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE);
  for(const key of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,key,gl.LINEAR);
  const uniforms=Object.fromEntries(['field','frame','origin','modelScale','center','screenSize','scale','tilt','azimuth','depth','maxDepth'].map(n=>[n,gl.getUniformLocation(program,n)]));
  gl.uniform1i(uniforms.field,0);
  let model=null;
  return {
    setModel(m){
      model=m;gl.bindTexture(gl.TEXTURE_2D,texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,m.width,m.height,0,gl.RGBA,gl.UNSIGNED_BYTE,m.data);
      gl.uniform2f(uniforms.frame,m.frame[0],m.frame[1]);
      gl.uniform2f(uniforms.origin,m.origin[0],m.origin[1]);gl.uniform1f(uniforms.modelScale,m.modelScale);
      gl.uniform1f(uniforms.maxDepth,.0024/m.modelScale);
    },
    draw({angle,tilt,depth,zoom,pan}){
      if(!model||!canvas.clientWidth||!canvas.clientHeight)return false;
      const dpr=Math.min(window.devicePixelRatio||1,1.5);
      const w=Math.max(1,Math.round(canvas.clientWidth*dpr)),h=Math.max(1,Math.round(canvas.clientHeight*dpr));
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      gl.viewport(0,0,w,h);gl.uniform2f(uniforms.screenSize,w,h);
      const t=tilt*Math.PI/180;
      const fit=Math.max(model.frame[0]/(w/h),model.frame[1]*Math.cos(t))*1.12;
      gl.uniform2f(uniforms.center,model.frame[0]*.5+pan[0],model.frame[1]*.5+pan[1]);
      gl.uniform1f(uniforms.scale,fit/zoom);
      gl.uniform1f(uniforms.tilt,t);gl.uniform1f(uniforms.azimuth,angle*Math.PI/180);
      gl.uniform1f(uniforms.depth,depth);
      gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
      return true;
    },
    dispose(){gl.deleteTexture(texture);gl.deleteBuffer(buffer);gl.deleteProgram(program);}
  };
}

export async function buildReliefModel(markup,viewBox,sourceViewBox){
  const [x,y,w,h]=viewBox.trim().split(/[ ,]+/).map(Number);
  if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0)throw Error('Invalid relief frame');
  const [sx,sy,sw,sh]=sourceViewBox.trim().split(/[ ,]+/).map(Number);
  const nativeMax=Math.max(sw,sh),cropMax=Math.max(w,h);
  const scale=Math.min(3,2048/cropMax);
  const width=Math.max(2,Math.round(w*scale)),height=Math.max(2,Math.round(h*scale));
  const source='<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" viewBox="'+viewBox+'" fill="none">'+markup+'</svg>';
  const url=URL.createObjectURL(new Blob([source],{type:'image/svg+xml'}));
  try{
    const image=new Image();
    image.src=url;await image.decode();
    const raster=document.createElement('canvas');raster.width=width;raster.height=height;
    const context=raster.getContext('2d',{willReadFrequently:true});context.drawImage(image,0,0,width,height);
    const rgba=context.getImageData(0,0,width,height).data;
    const alpha=new Uint8Array(width*height);
    for(let i=0;i<alpha.length;i++)alpha[i]=rgba[4*i+3];
    return {width,height,data:reliefPixels(alpha,width,height,Math.max(.65,nativeMax*scale/1800*1.7)),frame:[w/cropMax,h/cropMax],origin:[(x-sx)/nativeMax,(y-sy)/nativeMax],modelScale:cropMax/nativeMax};
  }finally{URL.revokeObjectURL(url);}
}
