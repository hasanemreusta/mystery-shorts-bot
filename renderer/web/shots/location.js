// Where it happened: a dot-matrix globe built from Natural Earth coastlines
// (public domain, world-atlas package), turning to the real coordinates,
// lit from the side like the terminator line. A red pin lands on the spot and
// the coordinates type out beneath it.
import * as THREE from 'three';
import { PALETTE, FONTS, canvas, tex, dust, makeCamera, handheld, range, easeInOut, expoOut, smooth, lerp, hashStr, clamp01 } from '../lib.js';
import { stage, basicPlane, LiveText } from './common.js';

const R = 1.6;

function latLonToVec(lat, lon, r = R) {
  const phi = (lon + 180) / 180 * Math.PI, theta = (90 - lat) / 180 * Math.PI;
  return new THREE.Vector3(-r * Math.cos(phi) * Math.sin(theta), r * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta));
}

function globeTexture(land) {
  const MW = 2048, MH = 1024;
  const mask = canvas(MW, MH), mx = mask.getContext('2d');
  mx.fillStyle = '#000'; mx.fillRect(0, 0, MW, MH);
  mx.fillStyle = '#fff';
  const feat = window.topojson.feature(land, land.objects.land);
  const project = ([lon, lat]) => [(lon + 180) / 360 * MW, (90 - lat) / 180 * MH];
  for (const f of feat.features) {
    const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
    for (const poly of polys) {
      mx.beginPath();
      for (const ring of poly) ring.forEach((pt, i) => { const [x, y] = project(pt); i ? mx.lineTo(x, y) : mx.moveTo(x, y); });
      mx.fill('evenodd');
    }
  }
  const px = mx.getImageData(0, 0, MW, MH).data;
  const TW = 4096, TH = 2048, c = canvas(TW, TH), ctx = c.getContext('2d');
  ctx.fillStyle = '#121418'; ctx.fillRect(0, 0, TW, TH);
  // graticule
  ctx.strokeStyle = 'rgba(200,190,170,0.10)'; ctx.lineWidth = 2;
  for (let lon = -180; lon <= 180; lon += 15) { const x = (lon + 180) / 360 * TW; ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, TH); ctx.stroke(); }
  for (let lat = -75; lat <= 75; lat += 15) { const y = (90 - lat) / 180 * TH; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(TW, y); ctx.stroke(); }
  // land as dots, spaced evenly on the sphere (wider apart in x near the poles)
  ctx.fillStyle = PALETTE.bone;
  const step = 9;
  for (let y = step / 2; y < TH; y += step) {
    const lat = 90 - y / TH * 180;
    const sx = step / Math.max(0.15, Math.cos(lat * Math.PI / 180));
    for (let x = (y / step % 2) * sx / 2; x < TW; x += sx) {
      const mxp = Math.floor(x / TW * MW), myp = Math.floor(y / TH * MH);
      if (px[(myp * MW + mxp) * 4] > 128) { ctx.globalAlpha = 0.85; ctx.beginPath(); ctx.arc(x, y, 2.6, 0, Math.PI * 2); ctx.fill(); }
    }
  }
  ctx.globalAlpha = 1;
  return c;
}

export default async function locationShot(v, { info, scene: sc, shared }) {
  const seed = hashStr('loc' + sc.scene_id);
  const lat = Number(v.lat), lon = Number(v.lon);
  const scene = stage({ fogNear: 10, fogFar: 30, ambient: 0.05 });

  const map = tex(globeTexture(shared.land));
  const globe = new THREE.Mesh(new THREE.SphereGeometry(R, 128, 96),
    new THREE.MeshStandardMaterial({ map, emissiveMap: map, emissive: 0x3a362e, emissiveIntensity: 0.55, roughness: 0.8 }));
  const pivot = new THREE.Group(); pivot.add(globe);
  pivot.position.y = -0.55;
  scene.add(pivot);

  // thin atmosphere rim
  const rim = new THREE.Mesh(new THREE.SphereGeometry(R * 1.035, 96, 64), new THREE.ShaderMaterial({
    transparent: true, side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: 'varying vec3 n; varying vec3 vpos; void main(){ n=normalize(normalMatrix*normal); vec4 mv=modelViewMatrix*vec4(position,1.); vpos=mv.xyz; gl_Position=projectionMatrix*mv; }',
    fragmentShader: 'varying vec3 n; varying vec3 vpos; void main(){ float f=pow(1.0-abs(dot(normalize(-vpos),n)),3.0); gl_FragColor=vec4(vec3(0.78,0.74,0.66)*f*0.55,f); }',
  }));
  pivot.add(rim);

  // pin: a stalk, a head, and rings that pulse outward on the surface
  const target = latLonToVec(lat, lon);
  const normal = target.clone().normalize();
  const pin = new THREE.Group();
  const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.42, 8), new THREE.MeshBasicMaterial({ color: PALETTE.redHex, toneMapped: false }));
  stalk.position.y = 0.21;
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.035, 24, 16), new THREE.MeshBasicMaterial({ color: PALETTE.redHex, toneMapped: false }));
  head.position.y = 0.42;
  pin.add(stalk, head);
  const rings = [0, 1, 2].map(() => {
    const m = new THREE.Mesh(new THREE.RingGeometry(0.05, 0.058, 64), new THREE.MeshBasicMaterial({ color: PALETTE.redHex, transparent: true, side: THREE.DoubleSide, toneMapped: false, depthWrite: false }));
    m.rotation.x = -Math.PI / 2; m.position.y = 0.004; pin.add(m); return m;
  });
  pin.position.copy(target);
  pin.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), normal);
  globe.add(pin);

  // turn the globe so the target faces the camera, starting well off to the side
  const facing = new THREE.Quaternion().setFromUnitVectors(normal, new THREE.Vector3(0, 0.28, 1).normalize());
  const startQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.25, -1.4, 0)).multiply(facing);

  const sun = new THREE.DirectionalLight(0xfff1dc, 2.2); sun.position.set(-4, 2, 3); scene.add(sun);
  const motes = dust(260, [8, 10, 6], seed); scene.add(motes);

  // labels
  const title = new LiveText(1600, 200, (ctx, txt) => {
    ctx.font = `400 120px ${FONTS.serif}`; ctx.fillStyle = PALETTE.bone; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    let s = 120; while (ctx.measureText(txt).width > 1540 && s > 50) { s -= 6; ctx.font = `400 ${s}px ${FONTS.serif}`; }
    ctx.fillText(txt, 800, 100);
  });
  title.set(v.place || '');
  const titleMesh = basicPlane(title.texture, 2.0, 1600 / 200, { opacity: 0, depthTest: false });
  titleMesh.renderOrder = 10;
  const coordStr = `${Math.abs(lat).toFixed(4)}° ${lat >= 0 ? 'N' : 'S'}   ${Math.abs(lon).toFixed(4)}° ${lon >= 0 ? 'E' : 'W'}`;
  const sub = new LiveText(1600, 200, (ctx, n) => {
    ctx.font = `700 66px ${FONTS.mono}`; ctx.fillStyle = PALETTE.red; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(coordStr.slice(0, n).padEnd(coordStr.length, ' '), 800, 50);
    if (v.date && n >= coordStr.length) { ctx.fillStyle = PALETTE.bone; ctx.globalAlpha = 0.8; ctx.fillText(v.date.toUpperCase(), 800, 140); }
  });
  const subMesh = basicPlane(sub.texture, 2.0, 1600 / 200, { depthTest: false });
  subMesh.renderOrder = 10;

  const camera = makeCamera(32);
  scene.add(camera);
  titleMesh.position.set(0, 1.22, -7); subMesh.position.set(0, 0.9, -7);
  camera.add(titleMesh, subMesh);

  const pinT = info.cue(v.place_cue, 0.42);
  const turnEnd = Math.max(1.2, pinT - 0.1);
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      const p = easeInOut(range(t, 0, turnEnd));
      pivot.quaternion.copy(startQ).slerp(facing, p);
      pivot.rotateY(-0.02 * t);                       // keeps a breath of motion after landing
      const z = lerp(9.8, 7.2, easeInOut(range(t, 0, info.dur)));
      camera.position.set(0, 0, z);
      camera.lookAt(0, -0.1, 0);
      handheld(camera, t, 0.8, seed % 11);

      const pk = range(t, pinT, pinT + 0.35);
      pin.scale.set(1, Math.max(0.001, expoOut(pk)), 1);
      pin.visible = pk > 0;
      rings.forEach((m, i) => {
        const ph = ((t - pinT) * 0.8 + i / 3) % 1;
        m.scale.setScalar(lerp(1, 3.5, ph));
        m.material.opacity = t > pinT ? (1 - ph) * 0.8 : 0;
      });
      titleMesh.material.opacity = smooth(range(t, pinT - 0.1, pinT + 0.4));
      sub.set(Math.floor(coordStr.length * clamp01((t - pinT - 0.2) / 0.9)));
    },
  };
}
