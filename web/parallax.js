const vertex = `
attribute vec2 position;
varying vec2 uv;
void main() {
  uv = vec2(position.x + 1., 1. - position.y) * .5;
  gl_Position = vec4(position, 0., 1.);
}`;
const fragment = `
precision highp float;
varying vec2 uv;
uniform sampler2D image;
uniform vec2 scale;
uniform vec2 shift;
uniform vec2 pixel;
uniform float blur;
void main() {
  vec2 source = (uv - .5) * scale + .5 + shift;
  vec4 color = texture2D(image, source);
  if (blur > .1) {
    vec4 total = vec4(color.rgb * color.a, color.a) * 2.;
    float count = 2.;
    for (int i = 0; i < 12; i++) {
      float a = float(i) * 2.399963;
      float r = sqrt((float(i) + .5) / 12.) * blur;
      vec4 t = texture2D(image, source + pixel * r * vec2(cos(a), sin(a)));
      total += vec4(t.rgb * t.a, t.a);
      count += 1.;
    }
    color = vec4(total.rgb / max(total.a, .00001), total.a / count);
  }
  gl_FragColor = color;
}`;

export function loadImage(url) {
  const image = new Image();
  image.src = url;
  return image.decode().then(() => image);
}

function program(gl) {
  const p = gl.createProgram();
  for (const [type, code] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, code);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
    gl.deleteShader(s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  gl.useProgram(p);
  return p;
}

export async function createRenderer(canvas, root, card) {
  const images = await Promise.all(card.layers.map(item => loadImage(root + '/' + item.file)));
  const gl = canvas.getContext('webgl', { alpha: false, antialias: false });
  if (!gl) throw new Error('WebGL unavailable');
  const p = program(gl);
  const uniforms = Object.fromEntries(['image','scale','shift','pixel','blur'].map(name => [name,gl.getUniformLocation(p,name)]));
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1,1,-1,-1,1,1,1]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(p,'position');
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position,2,gl.FLOAT,false,0,0);
  const textures = images.map(image => {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
    return t;
  });
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
  gl.uniform1i(uniforms.image,0);
  gl.uniform2f(uniforms.pixel,1/card.width,1/card.height);
  gl.clearColor(.12,.13,.12,1);
  return ({x,y,strength=.4,focus=null,soft=false,original=false}) => {
    const box = canvas.getBoundingClientRect();
    const dpr = Math.min(devicePixelRatio || 1,1.5);
    const width = Math.max(2,Math.round(box.width*dpr)), height = Math.max(2,Math.round(box.height*dpr));
    if (canvas.width !== width || canvas.height !== height) { canvas.width=width; canvas.height=height; }
    gl.viewport(0,0,width,height);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const ratio=card.width/card.height;
    const cropX=Math.min(1,box.width/box.height/ratio),cropY=Math.min(1,ratio/(box.width/box.height));
    const amount=original || !(card.amplitude>0)?0:.021*strength*(card.quality==='gentle'?.48:1);
    const zoom=original?1:.91;
    gl.uniform2f(uniforms.scale,cropX*zoom,cropY*zoom);
    for (let i=0;i<textures.length;i++) {
      const depth=card.layers[i].depth;
      gl.bindTexture(gl.TEXTURE_2D,textures[i]);
      gl.uniform2f(uniforms.shift,x*amount*depth*cropX,y*amount*depth*cropY*.45);
      let radius=focus===null?0:10*Math.min(1,Math.abs(depth-focus)*1.5);
      if (soft && i===textures.length-1 && focus===null) radius=1.6;
      gl.uniform1f(uniforms.blur,radius);
      gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
    }
  };
}
