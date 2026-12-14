import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { STLLoader } from 'three/addons/loaders/STLLoader.js'
import { t, initI18n, switchLang } from './i18n.js'

const wrap = document.getElementById('canvasWrap')
const placeholder = document.getElementById('placeholder')
const fileInput = document.getElementById('fileInput')
const btnReset = document.getElementById('btnReset')
const btnClear = document.getElementById('btnClear')
const fileName = document.getElementById('fileName')
const faceCount = document.getElementById('faceCount')
const vertexCount = document.getElementById('vertexCount')
const modelSize = document.getElementById('modelSize')
const modelVolume = document.getElementById('modelVolume')
const matCount = document.getElementById('matCount')
const matInfoItem = document.getElementById('matInfoItem')
const supportCount = document.getElementById('supportCount')
const supportInfoItem = document.getElementById('supportInfoItem')
const supportSummary = document.getElementById('supportSummary')
const printSizeText = document.getElementById('printSizeText')
const loadingOverlay = document.getElementById('loadingOverlay')

initI18n()

// ---------- Three.js 场景 ----------
const scene = new THREE.Scene()

const camera = new THREE.PerspectiveCamera(45, wrap.clientWidth / wrap.clientHeight, 0.1, 1000)
camera.position.set(5, 4, 8)

const renderer = new THREE.WebGLRenderer({ antialias: true })
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
renderer.setSize(wrap.clientWidth, wrap.clientHeight)
renderer.setClearColor(0x111827)
renderer.shadowMap.enabled = true
renderer.shadowMap.type = THREE.PCFSoftShadowMap
renderer.outputColorSpace = THREE.SRGBColorSpace
renderer.toneMapping = THREE.ACESFilmicToneMapping
renderer.toneMappingExposure = 1.0
wrap.appendChild(renderer.domElement)

const controls = new OrbitControls(camera, renderer.domElement)
controls.enableDamping = true
controls.dampingFactor = 0.12
controls.minDistance = 0.5
controls.maxDistance = 500
controls.target.set(0, 0, 0)

// ---------- 灯光 ----------
const ambientLight = new THREE.AmbientLight(0xffffff, 0.45)
scene.add(ambientLight)

const dirLight = new THREE.DirectionalLight(0xffffff, 1.6)
dirLight.position.set(5, 10, 7)
dirLight.castShadow = true
dirLight.shadow.mapSize.width = 2048
dirLight.shadow.mapSize.height = 2048
dirLight.shadow.camera.near = 0.5
dirLight.shadow.camera.far = 200
dirLight.shadow.bias = -0.0008
scene.add(dirLight)
scene.add(dirLight.target)

const fillLight = new THREE.DirectionalLight(0xffffff, 0.35)
fillLight.position.set(-6, 4, -6)
scene.add(fillLight)

const rimLight = new THREE.DirectionalLight(0xffffff, 0.25)
rimLight.position.set(0, 3, -10)
scene.add(rimLight)

const pointLight = new THREE.PointLight(0xffffff, 0, 60)
pointLight.position.set(4, 6, 5)
scene.add(pointLight)

const hemiLight = new THREE.HemisphereLight(0xffffff, 0x404040, 0)
scene.add(hemiLight)

let isPointLightMode = true

function setLightMode(pointMode) {
  isPointLightMode = pointMode
  const s = settings
  if (pointMode) {
    ambientLight.intensity = s.ambient * 0.7
    dirLight.intensity = s.keyLight
    fillLight.intensity = s.fill
    rimLight.intensity = s.rim
    pointLight.intensity = s.keyLight * 2
    hemiLight.intensity = 0
  } else {
    ambientLight.intensity = s.ambient
    dirLight.intensity = s.keyLight * 0.8
    fillLight.intensity = s.fill
    rimLight.intensity = s.rim
    pointLight.intensity = 0
    hemiLight.intensity = s.ambient * 0.5
  }
}

// ---------- 辅助元素 ----------
let gridHelper = new THREE.GridHelper(20, 40, 0x4a5568, 0x2d3748)
scene.add(gridHelper)

const groundGeo = new THREE.PlaneGeometry(60, 60)
const groundMat = new THREE.ShadowMaterial({ opacity: 0.35 })
const ground = new THREE.Mesh(groundGeo, groundMat)
ground.rotation.x = -Math.PI / 2
ground.position.y = -0.005
ground.receiveShadow = true
scene.add(ground)

// ---------- 渲染设置 ----------
const DEFAULT_SETTINGS = {
  mode: 'plain',
  roughness: 0.85,
  metalness: 0.0,
  exposure: 1.0,
  ambient: 0.45,
  keyLight: 1.6,
  fill: 0.35,
  rim: 0.25,
  shadows: true,
  grid: true,
  ground: true,
  wireframe: false,
  support: true,
  bgColor: '#111827',
}

let settings = { ...DEFAULT_SETTINGS }

// ---------- 模型管理 ----------
let currentMesh = null
let currentColor = '#ffffff'
let currentMaterial = null
let currentWireframe = null
let currentSupport = null     // floating / overhang highlight group
let currentAtlasTexture = null
let currentMaterials = []      // backend material list
let currentBlockColors = {}    // texture name -> {r,g,b}
let currentFile = null         // the File object of the loaded litematic
let modelBlockSize = null      // model size in blocks, for the mm readout
let unitMm = 10                // export scale: millimetres per block

function clearModel() {
  if (currentMesh) {
    scene.remove(currentMesh)
    currentMesh.traverse(o => {
      if (o.geometry) o.geometry.dispose()
      if (o.material) {
        if (Array.isArray(o.material)) o.material.forEach(m => m.dispose())
        else o.material.dispose()
      }
    })
    currentMesh = null
  }
  if (currentAtlasTexture) {
    currentAtlasTexture.dispose()
    currentAtlasTexture = null
  }
  currentMaterial = null
  currentWireframe = null
  currentSupport = null
  currentMaterials = []
  currentBlockColors = {}
  currentStlData = null
  currentStlName = 'model.stl'
  modelBlockSize = null
  placeholder.style.display = 'flex'
  fileName.textContent = '-'
  faceCount.textContent = '0'
  vertexCount.textContent = '0'
  modelSize.textContent = '-'
  modelVolume.textContent = '-'
  matInfoItem.style.display = 'none'
  if (supportInfoItem) supportInfoItem.style.display = 'none'
  if (supportSummary) supportSummary.textContent = '-'
  if (printSizeText) printSizeText.textContent = '-'
  // reset the ground/grid to the origin
  gridHelper.position.y = 0
  ground.position.y = -0.005
}

function computeVolume(geometry) {
  const pos = geometry.attributes.position
  if (!pos) return 0
  const indexAttr = geometry.index

  let vol = 0
  if (indexAttr) {
    for (let i = 0; i < indexAttr.count; i += 3) {
      const a = new THREE.Vector3().fromBufferAttribute(pos, indexAttr.getX(i))
      const b = new THREE.Vector3().fromBufferAttribute(pos, indexAttr.getX(i + 1))
      const c = new THREE.Vector3().fromBufferAttribute(pos, indexAttr.getX(i + 2))
      vol += a.dot(b.cross(c)) / 6
    }
  } else {
    for (let i = 0; i < pos.count; i += 3) {
      const a = new THREE.Vector3().fromBufferAttribute(pos, indexAttr.getX(i))
      const b = new THREE.Vector3().fromBufferAttribute(pos, indexAttr.getX(i + 1))
      const c = new THREE.Vector3().fromBufferAttribute(pos, indexAttr.getX(i + 2))
      vol += a.dot(b.cross(c)) / 6
    }
  }
  return Math.abs(vol)
}

// Place the grid and the ground so they sit on the model's lowest surface.
// The grid also grows with the model so it always covers the footprint.
let groundBottomY = 0
function updateGroundPlane(bottomY, modelWidth, modelDepth) {
  groundBottomY = bottomY
  gridHelper.position.y = bottomY
  ground.position.y = bottomY - 0.005

  if (modelWidth && modelDepth) {
    const span = Math.max(modelWidth, modelDepth, 2)
    const size = Math.ceil(span * 1.6)
    const divisions = Math.min(60, Math.max(10, Math.round(size)))
    const c1 = gridHelper.material.color.getHex()
    const c2 = gridHelper.material.color2 ? gridHelper.material.color2.getHex() : c1
    scene.remove(gridHelper)
    gridHelper.geometry.dispose()
    gridHelper.material.dispose()
    gridHelper = new THREE.GridHelper(size, divisions, c1, c2)
    gridHelper.position.y = bottomY
    gridHelper.visible = settings.grid
    scene.add(gridHelper)

    ground.scale.setScalar(Math.max(1, size / 20))
  }
}

function applyMaterialSettings() {
  if (!currentMaterial) return
  currentMaterial.roughness = settings.roughness
  currentMaterial.metalness = settings.metalness
  currentMaterial.needsUpdate = true
  renderer.toneMappingExposure = settings.exposure
}

function loadSTL(buffer, name) {
  const loader = new STLLoader()
  const geometry = loader.parse(buffer)

  geometry.computeVertexNormals()
  geometry.computeBoundingBox()
  const bb = geometry.boundingBox
  const size = bb.max.clone().sub(bb.min)
  const originalVolume = computeVolume(geometry)

  const placed = placeModel(geometry)

  const material = new THREE.MeshStandardMaterial({
    color: currentColor,
    roughness: settings.roughness,
    metalness: settings.metalness,
    flatShading: false,
    side: THREE.DoubleSide,
  })

  const mesh = new THREE.Mesh(geometry, material)
  mesh.castShadow = true
  mesh.receiveShadow = true

  const edges = new THREE.EdgesGeometry(geometry)
  const lineMat = new THREE.LineBasicMaterial({
    color: 0x000000,
    transparent: true,
    opacity: 0.08,
  })
  const wireframe = new THREE.LineSegments(edges, lineMat)

  clearModel()

  currentMesh = new THREE.Group()
  currentMesh.add(mesh)
  currentMesh.add(wireframe)
  currentMesh.userData.mesh = mesh
  currentMesh.userData.wireframe = wireframe
  scene.add(currentMesh)

  currentMaterial = material
  currentWireframe = wireframe
  currentMode = 'plain'

  placeholder.style.display = 'none'
  updateGroundPlane(placed.bottom, placed.width, placed.depth)

  fileName.textContent = name || t('unknown')
  const posAttr = geometry.attributes.position
  faceCount.textContent = Math.floor(posAttr.count / 3)
  vertexCount.textContent = posAttr.count
  modelSize.textContent = `${size.x.toFixed(2)} × ${size.y.toFixed(2)} × ${size.z.toFixed(2)}`
  modelVolume.textContent = `${originalVolume.toFixed(2)}`

  frameCamera(placed)
  applyMaterialSettings()
  refreshWireframeVisibility()
}

// ---------- textured / coloured mesh ----------
function loadMesh(zipBuffer, name) {
  // The server returns a zip with mesh.bin and atlas.png
  return JSZipLoad(zipBuffer).then(({ mesh, atlas, rects, issues }) => {
    const header = mesh.header
    const geometry = new THREE.BufferGeometry()

    geometry.setAttribute('position', new THREE.Float32BufferAttribute(mesh.positions, 3))
    geometry.setAttribute('normal', new THREE.Float32BufferAttribute(mesh.normals, 3))
    geometry.setAttribute('uv', new THREE.Float32BufferAttribute(mesh.uvs, 2))
    geometry.computeBoundingBox()

    const bb = geometry.boundingBox
    const size = bb.max.clone().sub(bb.min)
    // block-space bounds are needed to map the support flags onto the world
    const bb0 = bb.clone()
    const placed = placeModel(geometry)

    const material = new THREE.MeshStandardMaterial({
      vertexColors: true,
      roughness: settings.roughness,
      metalness: settings.metalness,
      side: THREE.DoubleSide,
    })

    const meshObj = new THREE.Mesh(geometry, material)
    meshObj.castShadow = true
    meshObj.receiveShadow = true
    meshObj.userData.faceMaterials = mesh.faces

    clearModel()
    currentMesh = new THREE.Group()
    currentMesh.add(meshObj)
    currentMesh.userData.mesh = meshObj
    currentMesh.userData.atlasRects = rects || {}
    scene.add(currentMesh)
    currentMaterial = material

    // highlights for blocks with nothing underneath
    currentSupport = buildSupportOverlay(issues, bb0, placed.scale)
    currentSupport.visible = settings.support
    currentMesh.add(currentSupport)
    updateSupportSummary(issues)

    currentMaterials = header.materials || []
    currentBlockColors = {}
    for (const m of currentMaterials) {
      currentBlockColors[m.texture] = { r: m.color[0], g: m.color[1], b: m.color[2] }
    }

    if (atlas) {
      currentAtlasTexture = new THREE.Texture(atlas)
      currentAtlasTexture.needsUpdate = true
      currentAtlasTexture.colorSpace = THREE.SRGBColorSpace
      currentAtlasTexture.magFilter = THREE.NearestFilter
      currentAtlasTexture.minFilter = THREE.LinearMipmapLinearFilter
      currentAtlasTexture.generateMipmaps = true
      currentAtlasTexture.wrapS = THREE.ClampToEdgeWrapping
      currentAtlasTexture.wrapT = THREE.ClampToEdgeWrapping
    }

    // the UVs need to address the atlas, not the source texture
    updateAtlasUVs()
    currentMode = 'texture'
    setMode('texture')

    placeholder.style.display = 'none'
    updateGroundPlane(placed.bottom, placed.width, placed.depth)

    fileName.textContent = name || t('unknown')
    faceCount.textContent = header.triangleCount
    vertexCount.textContent = header.vertexCount
    modelSize.textContent = `${size.x.toFixed(2)} × ${size.y.toFixed(2)} × ${size.z.toFixed(2)}`
    modelVolume.textContent = '-'
    matCount.textContent = currentMaterials.length
    matInfoItem.style.display = ''
    modelBlockSize = { x: size.x, y: size.y, z: size.z }
    updatePrintSize()

    frameCamera(placed)
    applyMaterialSettings()
    refreshWireframeVisibility()
    buildColorMap()
  })
}

// Minimal zip reader: we only need to pull two entries out of the archive.
// Uses DecompressionStream when available, else falls back to stored entries.
async function JSZipLoad(buffer) {
  const bytes = new Uint8Array(buffer)
  const entries = await readZipEntries(bytes)
  const mesh = parseMesh(entries['mesh.bin'])
  let atlas = null
  if (entries['atlas.png']) {
    atlas = await blobToImage(entries['atlas.png'])
  }
  // the atlas rects travel with the mesh header
  const rects = {}
  for (const m of (mesh.header.materials || [])) {
    if (m.uv && m.texture) rects[m.texture] = m.uv
  }
  return { mesh, atlas, rects, issues: mesh.issues || [] }
}

async function readZipEntries(bytes) {
  // locate the End Of Central Directory record
  let eocd = -1
  for (let i = bytes.length - 22; i >= 0 && i > bytes.length - 66000; i--) {
    if (bytes[i] === 0x50 && bytes[i + 1] === 0x4b && bytes[i + 2] === 0x05 && bytes[i + 3] === 0x06) {
      eocd = i
      break
    }
  }
  if (eocd < 0) throw new Error('not a zip file')

  const view = new DataView(bytes.buffer)
  const count = view.getUint16(eocd + 10, true)
  let offset = view.getUint32(eocd + 16, true)

  const out = {}
  for (let i = 0; i < count; i++) {
    if (view.getUint32(offset, true) !== 0x02014b50) break
    const method = view.getUint16(offset + 10, true)
    const compSize = view.getUint32(offset + 20, true)
    const nameLen = view.getUint16(offset + 28, true)
    const extraLen = view.getUint16(offset + 30, true)
    const commentLen = view.getUint16(offset + 32, true)
    const localOffset = view.getUint32(offset + 42, true)
    const name = new TextDecoder().decode(bytes.subarray(offset + 46, offset + 46 + nameLen))

    // read the local header to find the data offset
    const lhNameLen = view.getUint16(localOffset + 26, true)
    const lhExtraLen = view.getUint16(localOffset + 28, true)
    const dataStart = localOffset + 30 + lhNameLen + lhExtraLen
    const raw = bytes.subarray(dataStart, dataStart + compSize)

    if (method === 0) {
      out[name] = raw
    } else if (method === 8) {
      out[name] = await inflate(raw)
    } else {
      throw new Error('unsupported zip compression: ' + method)
    }
    offset += 46 + nameLen + extraLen + commentLen
  }
  return out
}

async function inflate(data) {
  if (typeof DecompressionStream === 'undefined') {
    throw new Error('this browser cannot decompress the response')
  }
  const ds = new DecompressionStream('deflate-raw')
  const stream = new Blob([data]).stream().pipeThrough(ds)
  return new Uint8Array(await new Response(stream).arrayBuffer())
}

function parseMesh(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const magic = String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3])
  if (magic !== 'L2SM') throw new Error('bad mesh format')
  const headerLen = view.getUint32(4, true)
  const header = JSON.parse(new TextDecoder().decode(bytes.subarray(8, 8 + headerLen)))

  let off = 8 + headerLen
  const readFloats = (n) => {
    const arr = new Float32Array(n)
    for (let i = 0; i < n; i++) {
      arr[i] = view.getFloat32(off + i * 4, true)
    }
    off += n * 4
    return arr
  }
  const positions = readFloats(header.vertexCount * 3)
  const normals = readFloats(header.vertexCount * 3)
  const uvs = readFloats(header.vertexCount * 2)
  const faces = new Uint32Array(header.triangleCount)
  for (let i = 0; i < header.triangleCount; i++) {
    faces[i] = view.getUint32(off + i * 4, true)
  }
  off += header.triangleCount * 4

  // Optional trailing section: (x, y, z, kind) per problematic block, 4 int32
  // each. Older servers stop right after the faces, so bail out gracefully.
  const issues = []
  if (off + 4 <= bytes.byteLength) {
    const n = view.getUint32(off, true)
    off += 4
    if (off + n * 16 <= bytes.byteLength) {
      for (let i = 0; i < n; i++) {
        issues.push([
          view.getInt32(off, true),
          view.getInt32(off + 4, true),
          view.getInt32(off + 8, true),
          view.getInt32(off + 12, true),
        ])
        off += 16
      }
    }
  }
  return { header, positions, normals, uvs, faces, issues }
}

// ---------- 支撑检查高亮 ----------
// Blocks the backend flagged are drawn with depthTest off so they stay visible
// through the model.  Overhangs only get their exposed underside quad (that is
// the surface the printer has to support), floating islands get the whole box.
const SUPPORT_COLORS = { 0: 0xff3b30, 1: 0xffa726 }

function buildSupportGeometry(cells, cx, cz, minY, scale, wholeBox) {
  // Return {faces, edges} BufferGeometries in model space.
  const facePos = []
  const edgePos = []
  // local corners of one block, in block units
  const x0 = (x) => (x - cx) * scale
  const x1 = (x) => (x + 1 - cx) * scale
  const y0 = (y) => (y - minY) * scale
  const y1 = (y) => (y + 1 - minY) * scale
  const z0 = (z) => (z - cz) * scale
  const z1 = (z) => (z + 1 - cz) * scale

  for (const [x, y, z] of cells) {
    // bottom face, slightly lifted so it does not fight with the model below
    const by = y0(y) + scale * 0.004
    const quad = [
      [x0(x), by, z0(z)], [x1(x), by, z0(z)],
      [x1(x), by, z1(z)], [x0(x), by, z1(z)],
    ]
    const tri = (a, b, c) => facePos.push(...a, ...b, ...c)
    tri(quad[0], quad[1], quad[2])
    tri(quad[0], quad[2], quad[3])
    for (let i = 0; i < 4; i++) {
      edgePos.push(...quad[i], ...quad[(i + 1) % 4])
    }

    if (wholeBox) {
      const ring = [
        [x0(x), z0(z)], [x1(x), z0(z)], [x1(x), z1(z)], [x0(x), z1(z)],
      ]
      const yb = y0(y)
      const yt = y1(y)
      for (const [px, pz] of ring) {
        edgePos.push(px, yb, pz, px, yt, pz)          // verticals
      }
      for (let i = 0; i < 4; i++) {
        const a = ring[i]
        const b = ring[(i + 1) % 4]
        edgePos.push(a[0], yt, a[1], b[0], yt, b[1])  // top ring
      }
      // vertical sides, so the island reads as a solid block
      for (let i = 0; i < 4; i++) {
        const a = ring[i]
        const b = ring[(i + 1) % 4]
        tri([a[0], yb, a[1]], [b[0], yb, b[1]], [b[0], yt, b[1]])
        tri([a[0], yb, a[1]], [b[0], yt, b[1]], [a[0], yt, a[1]])
      }
      tri([x0(x), yt, z0(z)], [x1(x), yt, z0(z)], [x1(x), yt, z1(z)])
      tri([x0(x), yt, z0(z)], [x1(x), yt, z1(z)], [x0(x), yt, z1(z)])
    }
  }

  const faces = new THREE.BufferGeometry()
  faces.setAttribute('position', new THREE.Float32BufferAttribute(facePos, 3))
  faces.computeVertexNormals()

  const edges = new THREE.BufferGeometry()
  edges.setAttribute('position', new THREE.Float32BufferAttribute(edgePos, 3))
  return { faces, edges }
}

function buildSupportOverlay(issues, bb0, scale) {
  const group = new THREE.Group()
  group.name = 'supportHighlight'
  if (!issues || !issues.length) return group

  // block coords -> world: the mesh was built from (block + local vertex), then
  // scaled by `scale` around the model centre and dropped onto y = 0.
  const cx = (bb0.min.x + bb0.max.x) / 2
  const cz = (bb0.min.z + bb0.max.z) / 2
  const minY = bb0.min.y

  const buckets = { 0: [], 1: [] }
  for (const [x, y, z, kind] of issues) {
    buckets[kind === 0 ? 0 : 1].push([x, y, z])
  }

  for (const kind of [0, 1]) {
    const cells = buckets[kind]
    if (!cells.length) continue
    const color = SUPPORT_COLORS[kind]
    const floating = kind === 0
    const { faces, edges } = buildSupportGeometry(cells, cx, cz, minY, scale, floating)

    const fill = new THREE.Mesh(faces, new THREE.MeshBasicMaterial({
      color,
      transparent: true,
      opacity: floating ? 0.35 : 0.5,
      depthTest: false,
      depthWrite: false,
      side: THREE.DoubleSide,
    }))
    const lines = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: floating ? 1.0 : 0.9,
      depthTest: false,
      depthWrite: false,
    }))
    fill.renderOrder = 20
    lines.renderOrder = 21
    fill.frustumCulled = false
    lines.frustumCulled = false
    group.add(fill)
    group.add(lines)
  }
  return group
}

function updateSupportSummary(issues) {
  const floating = (issues || []).filter(i => i[3] === 0).length
  const overhang = (issues || []).length - floating
  const text = floating || overhang
    ? `${t('supportFloating')} ${floating} · ${t('supportOverhang')} ${overhang}`
    : t('supportNone')
  if (supportSummary) supportSummary.textContent = text
  if (supportCount) supportCount.textContent = `${floating} / ${overhang}`
  if (supportInfoItem) supportInfoItem.style.display = ''
}

// ---------- 导出比例 ----------
function updatePrintSize() {
  if (!printSizeText) return
  if (!modelBlockSize) {
    printSizeText.textContent = '-'
    return
  }
  const mm = Number(unitMm) || 10
  const w = modelBlockSize.x * mm
  const h = modelBlockSize.y * mm
  const d = modelBlockSize.z * mm
  // the ratio is expressed against reality: 1 block ~ 1 m, so 10 mm per block
  // is 1:100
  const ratio = Math.round(1000 / mm)
  const hint = t('ratioHint').replace('{mm}', String(mm)).replace('{scale}', String(ratio))
  printSizeText.textContent =
    `${w.toFixed(1)} × ${h.toFixed(1)} × ${d.toFixed(1)} mm  ·  ${hint}`
}

function blobToImage(bytes) {  return new Promise((resolve, reject) => {
    const blob = new Blob([bytes], { type: 'image/png' })
    const url = URL.createObjectURL(blob)
    const img = new Image()
    img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
    img.onerror = (e) => { URL.revokeObjectURL(url); reject(e) }
    img.src = url
  })
}

// ---------- 显示模式 ----------
let currentMode = 'plain'

function applyVertexColors() {
  if (!currentMesh || !currentMaterials.length) return
  const mesh = currentMesh.userData.mesh
  if (!mesh) return

  const geometry = mesh.geometry
  const count = geometry.attributes.position.count
  const colors = new Float32Array(count * 3)

  if (currentMode === 'plain') {
    const c = new THREE.Color(currentColor)
    for (let i = 0; i < count; i++) {
      colors[i * 3] = c.r; colors[i * 3 + 1] = c.g; colors[i * 3 + 2] = c.b
    }
  } else if (currentMode === 'color') {
    // per-face colour: find the material of the face this vertex belongs to
    const faceMat = mesh.userData.faceMaterials
    if (faceMat) {
      for (let i = 0; i < count; i++) {
        const mat = currentMaterials[faceMat[Math.floor(i / 3)]] || currentMaterials[0]
        const c = mat ? mat.color : [200, 200, 200]
        colors[i * 3] = c[0] / 255; colors[i * 3 + 1] = c[1] / 255; colors[i * 3 + 2] = c[2] / 255
      }
    }
  } else if (currentMode === 'texture') {
    // textured: the texture provides the colour, keep vertex colours white
    for (let i = 0; i < count; i++) {
      colors[i * 3] = 1; colors[i * 3 + 1] = 1; colors[i * 3 + 2] = 1
    }
  }

  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  if (currentMaterial) {
    currentMaterial.map = (currentMode === 'texture' && currentAtlasTexture) ? currentAtlasTexture : null
    currentMaterial.vertexColors = true
    currentMaterial.needsUpdate = true
  }
}

// Rewrite the UVs so they address the atlas instead of the original texture.
function updateAtlasUVs() {
  if (!currentMesh || !currentAtlasTexture) return
  const mesh = currentMesh.userData.mesh
  if (!mesh) return

  const rects = currentMesh.userData.atlasRects || {}
  const materials = currentMaterials
  const geometry = mesh.geometry
  const uvAttr = geometry.attributes.uv
  const faceMat = mesh.userData.faceMaterials
  if (!faceMat) return

  // vertices are laid out triangle by triangle, 3 per triangle
  const vertexCount = uvAttr.count
  for (let i = 0; i < vertexCount; i++) {
    const faceIndex = Math.floor(i / 3)
    const mat = materials[faceMat[faceIndex]]
    if (!mat) continue
    const rect = rects[mat.texture]
    if (!rect) continue
    const u = uvAttr.getX(i)
    // Minecraft measures V downwards from the top of the texture, while GL
    // measures it upwards from the bottom, so the V has to be mirrored.
    const v = 1 - uvAttr.getY(i)
    uvAttr.setXY(i, rect[0] + u * (rect[2] - rect[0]), rect[1] + v * (rect[3] - rect[1]))
  }
  uvAttr.needsUpdate = true
}

function setMode(mode) {
  currentMode = mode
  document.querySelectorAll('.mode-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.mode === mode)
  })
  const hints = { plain: 'modePlainHint', color: 'modeColorHint', texture: 'modeTextureHint' }
  const hintEl = document.getElementById('modeHint')
  if (hintEl) {
    hintEl.textContent = t(hints[mode])
    hintEl.setAttribute('data-i18n', hints[mode])
  }
  const colorSection = document.getElementById('colorMapSection')
  if (colorSection) colorSection.style.display = mode === 'color' ? '' : 'none'
  applyVertexColors()
}

// ---------- 方块颜色映射 ----------
function buildColorMap() {
  const container = document.getElementById('colorMap')
  if (!container) return
  container.innerHTML = ''
  const seen = new Map()
  for (const m of currentMaterials) {
    if (seen.has(m.texture)) continue
    seen.set(m.texture, m)
  }
  for (const [texture, m] of seen) {
    const row = document.createElement('div')
    row.className = 'color-map-row'

    const swatch = document.createElement('input')
    swatch.type = 'color'
    swatch.className = 'color-map-swatch'
    const c = m.color || [128, 128, 128]
    swatch.value = '#' + [c[0], c[1], c[2]].map(v => v.toString(16).padStart(2, '0')).join('')
    swatch.addEventListener('input', () => {
      const hex = swatch.value
      m.color = [
        parseInt(hex.slice(1, 3), 16),
        parseInt(hex.slice(3, 5), 16),
        parseInt(hex.slice(5, 7), 16),
      ]
      applyVertexColors()
    })

    const label = document.createElement('span')
    label.className = 'color-map-label'
    label.textContent = texture.replace(/^.*[:/]/, '')

    row.appendChild(swatch)
    row.appendChild(label)
    container.appendChild(row)
  }
}

// ---------- 设置面板 ----------
function bindSlider(id, valId, key, digits = 2) {
  const el = document.getElementById(id)
  const val = document.getElementById(valId)
  if (!el) return
  el.value = settings[key]
  if (val) val.textContent = Number(settings[key]).toFixed(digits)
  el.addEventListener('input', () => {
    settings[key] = parseFloat(el.value)
    if (val) val.textContent = settings[key].toFixed(digits)
    applyMaterialSettings()
    setLightMode(isPointLightMode)
  })
}

function bindToggle(id, key, onChange) {
  const el = document.getElementById(id)
  if (!el) return
  el.checked = settings[key]
  el.addEventListener('change', () => {
    settings[key] = el.checked
    if (onChange) onChange(el.checked)
  })
}

function initSettingsPanel() {
  bindSlider('setRoughness', 'valRoughness', 'roughness')
  bindSlider('setMetalness', 'valMetalness', 'metalness')
  bindSlider('setExposure', 'valExposure', 'exposure')
  bindSlider('setAmbient', 'valAmbient', 'ambient')
  bindSlider('setKeyLight', 'valKeyLight', 'keyLight')
  bindSlider('setFillLight', 'valFillLight', 'fill')
  bindSlider('setRimLight', 'valRimLight', 'rim')

  bindToggle('setShadows', 'shadows', v => {
    renderer.shadowMap.enabled = v
    dirLight.castShadow = v
    scene.traverse(o => { if (o.isMesh) o.receiveShadow = v })
  })
  bindToggle('setGrid', 'grid', v => { gridHelper.visible = v })
  bindToggle('setGround', 'ground', v => { ground.visible = v })
  bindToggle('setWireframe', 'wireframe', () => refreshWireframeVisibility())
  bindToggle('setSupport', 'support', v => {
    if (currentSupport) currentSupport.visible = v
  })

  const bg = document.getElementById('setBgColor')
  if (bg) {
    bg.value = settings.bgColor
    bg.addEventListener('input', () => {
      settings.bgColor = bg.value
      renderer.setClearColor(settings.bgColor)
    })
  }

  document.querySelectorAll('.mode-btn').forEach(btn => {
    btn.addEventListener('click', () => setMode(btn.dataset.mode))
  })

  const panel = document.getElementById('settingsPanel')
  const btnOpen = document.getElementById('btnSettings')
  const btnClose = document.getElementById('btnCloseSettings')
  // the panel takes width away from the canvas, so the renderer has to be told
  const reflow = () => {
    resize()
    setTimeout(resize, 280)   // after the width transition
  }
  if (btnOpen) btnOpen.addEventListener('click', () => {
    panel.classList.toggle('open')
    reflow()
  })
  if (btnClose) btnClose.addEventListener('click', () => {
    panel.classList.remove('open')
    reflow()
  })

  const reset = document.getElementById('btnResetSettings')
  if (reset) {
    reset.addEventListener('click', () => {
      settings = { ...DEFAULT_SETTINGS }
      applyAllSettingsToUI()
      applyMaterialSettings()
      setLightMode(isPointLightMode)
      renderer.shadowMap.enabled = settings.shadows
      dirLight.castShadow = settings.shadows
      gridHelper.visible = settings.grid
      ground.visible = settings.ground
      renderer.setClearColor(settings.bgColor)
      refreshWireframeVisibility()
      setMode(settings.mode)
    })
  }
}

function applyAllSettingsToUI() {
  const map = {
    setRoughness: 'roughness', setMetalness: 'metalness', setExposure: 'exposure',
    setAmbient: 'ambient', setKeyLight: 'keyLight', setFillLight: 'fill',
    setRimLight: 'rim', setShadows: 'shadows', setGrid: 'grid',
    setGround: 'ground', setWireframe: 'wireframe',
  }
  for (const [id, key] of Object.entries(map)) {
    const el = document.getElementById(id)
    if (!el) continue
    if (el.type === 'checkbox') el.checked = settings[key]
    else el.value = settings[key]
  }
  const bg = document.getElementById('setBgColor')
  if (bg) bg.value = settings.bgColor
  const vals = {
    valRoughness: 'roughness', valMetalness: 'metalness', valExposure: 'exposure',
    valAmbient: 'ambient', valKeyLight: 'keyLight', valFillLight: 'fill', valRimLight: 'rim',
  }
  for (const [id, key] of Object.entries(vals)) {
    const el = document.getElementById(id)
    if (el) el.textContent = Number(settings[key]).toFixed(2)
  }
}

function refreshWireframeVisibility() {
  if (!currentWireframe) return
  currentWireframe.visible = settings.wireframe
}

function setModelColor(color) {
  currentColor = color
  if (currentMode === 'plain') applyVertexColors()
}

// Scale and position a geometry so it fills the view nicely: the lowest
// surface sits on y = 0 and the model is centred on the origin.
function placeModel(geometry) {
  geometry.computeBoundingBox()
  const bb = geometry.boundingBox
  const size = bb.max.clone().sub(bb.min)
  const maxDim = Math.max(size.x, size.y, size.z) || 1

  const scale = 5 / maxDim
  geometry.scale(scale, scale, scale)
  geometry.computeBoundingBox()

  const bb2 = geometry.boundingBox
  const cx = (bb2.min.x + bb2.max.x) / 2
  const cz = (bb2.min.z + bb2.max.z) / 2
  geometry.translate(-cx, -bb2.min.y, -cz)
  geometry.computeBoundingBox()

  return {
    size,
    scale,
    bottom: 0,
    width: bb2.max.x - bb2.min.x,
    depth: bb2.max.z - bb2.min.z,
    height: bb2.max.y - bb2.min.y,
  }
}

// Frame the camera so the whole model fits in view.
function frameCamera(placed) {
  const dist = Math.max(placed.width, placed.height, placed.depth) * 1.2
  camera.position.set(dist * 0.7, placed.height * 0.6 + dist * 0.35, dist * 0.85)
  controls.target.set(0, placed.height * 0.45, 0)
  controls.update()
}

// ---------- 颜色选择 ----------
document.querySelectorAll('.color-swatch').forEach(el => {
  el.addEventListener('click', () => {
    document.querySelectorAll('.color-swatch').forEach(s => s.classList.remove('active'))
    el.classList.add('active')
    setModelColor(el.dataset.color)
  })
})

// ---------- 当前 STL 数据（用于下载）----------
let currentStlData = null
let currentStlName = 'model.stl'

// ---------- Litematic 上传 ----------
const litematicInput = document.getElementById('litematicInput')
const btnDownload = document.getElementById('btnDownload')
const btnDownload3mf = document.getElementById('btnDownload3mf')

function setLoading(on) {
  loadingOverlay.style.display = on ? 'flex' : 'none'
}

async function uploadLitematic(file) {
  setLoading(true)
  try {
    const formData = new FormData()
    formData.append('file', file)

    // Prefer the textured mesh when a Minecraft path is configured; fall
    // back to the plain STL otherwise.
    let meshResp = null
    try {
      const probe = await fetch('/api/config')
      const cfg = await probe.json()
      if (cfg.status && cfg.status.ready) {
        meshResp = await fetch('/api/mesh', { method: 'POST', body: formData })
      }
    } catch (err) {
      meshResp = null
    }

    if (meshResp && meshResp.ok) {
      const zipBlob = await meshResp.blob()
      const name = file.name.replace(/\.litematic$/i, '.stl')
      await loadMesh(await zipBlob.arrayBuffer(), name)
      // also keep a plain STL for the download button
      const stlForm = new FormData()
      stlForm.append('file', file)
      const stlResp = await fetch('/convert', { method: 'POST', body: stlForm })
      if (stlResp.ok) {
        currentStlData = await stlResp.blob()
        currentStlName = name
      }
      return
    }

    const resp = await fetch('/convert', { method: 'POST', body: formData })
    if (!resp.ok) {
      const text = await resp.text()
      throw new Error(text)
    }
    const blob = await resp.blob()
    currentStlData = blob
    currentStlName = file.name.replace(/\.litematic$/i, '.stl')
    loadSTL(await blob.arrayBuffer(), currentStlName)
  } catch (err) {
    alert(t('errLitematic') + err.message)
  } finally {
    setLoading(false)
  }
}

litematicInput.addEventListener('change', async e => {
  const file = e.target.files[0]
  if (!file) return
  currentFile = file
  await uploadLitematic(file)
  litematicInput.value = ''
})

// ---------- 下载 STL ----------
btnDownload.addEventListener('click', () => {
  if (!currentStlData) {
    alert(t('errNoModel'))
    return
  }
  const url = URL.createObjectURL(currentStlData)
  const a = document.createElement('a')
  a.href = url
  a.download = currentStlName
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
})

btnDownload3mf.addEventListener('click', async () => {
  if (!currentFile) {
    alert(t('errNoModel'))
    return
  }
  setLoading(true)
  try {
    const formData = new FormData()
    formData.append('file', currentFile)
    const resp = await fetch('/api/export/3mf', { method: 'POST', body: formData })
    if (!resp.ok) {
      const text = await resp.text()
      throw new Error(text)
    }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = currentFile.name.replace(/\.litematic$/i, '.3mf')
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (err) {
    alert(t('errLitematic') + err.message)
  } finally {
    setLoading(false)
  }
})

// ---------- 文件处理 ----------
fileInput.addEventListener('change', e => {
  const file = e.target.files[0]
  if (!file) return
  // An opened STL has no litematic behind it, so 3MF export is not possible.
  currentFile = null
  const reader = new FileReader()
  reader.onload = ev => {
    try {
      loadSTL(ev.target.result, file.name)
      currentStlData = new Blob([ev.target.result])
      currentStlName = file.name
    } catch (err) {
      alert(t('errStlParse') + err.message)
    }
  }
  reader.readAsArrayBuffer(file)
  fileInput.value = ''
})

// 拖拽支持
wrap.addEventListener('dragover', e => { e.preventDefault(); wrap.style.outline = '2px dashed #e94560' })
wrap.addEventListener('dragleave', () => { wrap.style.outline = '' })
wrap.addEventListener('drop', e => {
  e.preventDefault()
  wrap.style.outline = ''
  const file = e.dataTransfer.files[0]
  if (!file) return
  if (file.name.toLowerCase().endsWith('.stl')) {
    // An opened STL has no litematic behind it, so 3MF export is not possible.
    currentFile = null
    const reader = new FileReader()
    reader.onload = ev => {
      try {
        loadSTL(ev.target.result, file.name)
      } catch (err) {
        alert(t('errStlParse') + err.message)
      }
    }
    reader.readAsArrayBuffer(file)
  } else if (file.name.toLowerCase().endsWith('.litematic')) {
    currentFile = file
    uploadLitematic(file)
  } else {
    alert(t('errDropStl'))
  }
})

btnReset.addEventListener('click', () => {
  camera.position.set(5, 4, 8)
  controls.target.set(0, 0, 0)
  controls.update()
})

btnClear.addEventListener('click', () => {
  currentFile = null
  clearModel()
})

// ---------- 主题切换 ----------
const btnTheme = document.getElementById('btnTheme')
btnTheme.addEventListener('click', () => {
  const isDark = document.body.getAttribute('data-theme') !== 'light'
  document.body.setAttribute('data-theme', isDark ? 'light' : '')
  btnTheme.textContent = isDark ? t('themeLight') : t('themeDark')
  renderer.setClearColor(isDark ? 0xe8ecf1 : settings.bgColor)
  // 更新网格颜色
  const c1 = isDark ? 0xcccccc : 0x4a5568
  const c2 = isDark ? 0xaaaaaa : 0x2d3748
  gridHelper.material.color.setHex(c1)
  if (gridHelper.material.color2) gridHelper.material.color2.setHex(c2)
})

// ---------- 光照模式切换 ----------
const btnLightMode = document.getElementById('btnLightMode')
btnLightMode.addEventListener('click', () => {
  const pointMode = !isPointLightMode
  setLightMode(pointMode)
  btnLightMode.textContent = pointMode ? t('lightPoint') : t('lightAmbient')
  btnLightMode.classList.toggle('active', pointMode)
})

// ---------- 语言切换 ----------
const btnLang = document.getElementById('btnLang')
btnLang.addEventListener('click', () => {
  switchLang()
  btnLang.textContent = t('langSwitch')
  const isDark = document.body.getAttribute('data-theme') === 'light'
  btnTheme.textContent = isDark ? t('themeLight') : t('themeDark')
  btnLightMode.textContent = isPointLightMode ? t('lightPoint') : t('lightAmbient')
  setMode(currentMode)
})

// ---------- Minecraft 配置 ----------
async function loadMcConfig() {
  try {
    const resp = await fetch('/api/config')
    const cfg = await resp.json()
    const mc = cfg.minecraft || {}
    const status = cfg.status || {}
    const pathInput = document.getElementById('mcPathInput')
    if (pathInput) pathInput.value = mc.path || ''
    const sizeSelect = document.getElementById('textureSizeSelect')
    if (sizeSelect) sizeSelect.value = String(mc.texture_size ?? status.textureSize ?? 16)

    const unitInput = document.getElementById('unitMmInput')
    if (unitInput) {
      const ex = cfg.export || {}
      unitInput.value = ex.unit_mm ?? '10'
      const parsed = parseFloat(ex.unit_mm)
      if (Number.isFinite(parsed) && parsed > 0) unitMm = parsed
      updatePrintSize()
    }

    const packSelect = document.getElementById('mcPackSelect')
    if (packSelect) {
      packSelect.innerHTML = ''
      const none = document.createElement('option')
      none.value = ''
      none.textContent = t('noResourcePack')
      packSelect.appendChild(none)
      for (const p of (status.packs || [])) {
        const opt = document.createElement('option')
        opt.value = p
        opt.textContent = p.split(/[\\/]/).pop()
        packSelect.appendChild(opt)
      }
      packSelect.value = mc.resourcepack || ''
    }

    const mcStatus = document.getElementById('mcStatus')
    if (mcStatus) {
      mcStatus.textContent = status.ready ? t('mcReady') : t('mcNotSet')
      mcStatus.className = 'status ' + (status.ready ? 'ok' : 'warn')
    }
  } catch (err) {
    console.error(err)
  }
}

async function saveMcConfig() {
  const pathInput = document.getElementById('mcPathInput')
  const packSelect = document.getElementById('mcPackSelect')
  const sizeSelect = document.getElementById('textureSizeSelect')
  const unitInput = document.getElementById('unitMmInput')
  const mcStatus = document.getElementById('mcStatus')
  try {
    const resp = await fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        minecraft: {
          path: pathInput ? pathInput.value.trim() : '',
          resourcepack: packSelect ? packSelect.value : '',
          texture_size: sizeSelect ? sizeSelect.value : '16',
        },
        export: {
          unit_mm: unitInput ? unitInput.value : '10',
        },
      }),
    })
    const cfg = await resp.json()
    const status = cfg.status || {}
    const applied = parseFloat(unitInput ? unitInput.value : '10')
    if (Number.isFinite(applied) && applied > 0) {
      unitMm = applied
      updatePrintSize()
      await refreshStl()
    }
    if (mcStatus) {
      mcStatus.textContent = status.ready ? t('saved') + ' · ' + t('mcReady') : t('mcNotSet')
      mcStatus.className = 'status ' + (status.ready ? 'ok' : 'warn')
    }
  } catch (err) {
    if (mcStatus) {
      mcStatus.textContent = err.message
      mcStatus.className = 'status warn'
    }
  }
}

const btnSaveMc = document.getElementById('btnSaveMc')
if (btnSaveMc) btnSaveMc.addEventListener('click', saveMcConfig)

// ---------- 导出比例 ----------
// The ratio lives on the server (config.ini export.unit_mm) because both the
// STL and the 3MF are generated there, so changing it means saving the config
// and re-fetching the STL, otherwise the download button hands out a file at
// the old scale.
const unitMmInput = document.getElementById('unitMmInput')
const btnApplyScale = document.getElementById('btnApplyScale')
const scaleStatus = document.getElementById('scaleStatus')

async function refreshStl() {
  if (!currentFile) return
  setLoading(true)
  try {
    const form = new FormData()
    form.append('file', currentFile)
    const resp = await fetch('/convert', { method: 'POST', body: form })
    if (resp.ok) {
      currentStlData = await resp.blob()
      currentStlName = currentFile.name.replace(/\.litematic$/i, '.stl')
    }
  } finally {
    setLoading(false)
  }
}

if (unitMmInput) {
  unitMmInput.addEventListener('input', () => {
    const v = parseFloat(unitMmInput.value)
    if (Number.isFinite(v) && v > 0) {
      unitMm = v
      updatePrintSize()
    }
  })
}

async function applyExportScale() {
  const v = parseFloat(unitMmInput ? unitMmInput.value : '10')
  if (!Number.isFinite(v) || v <= 0) {
    if (scaleStatus) {
      scaleStatus.textContent = '×'
      scaleStatus.className = 'status warn'
    }
    return
  }
  const sizeSelect = document.getElementById('textureSizeSelect')
  const packSelect = document.getElementById('mcPackSelect')
  const pathInput = document.getElementById('mcPathInput')
  try {
    await fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        minecraft: {
          path: pathInput ? pathInput.value.trim() : '',
          resourcepack: packSelect ? packSelect.value : '',
          texture_size: sizeSelect ? sizeSelect.value : '16',
        },
        export: { unit_mm: String(v) },
      }),
    })
    unitMm = v
    updatePrintSize()
    // regenerate the STL so the download matches the new scale
    await refreshStl()
    if (scaleStatus) {
      scaleStatus.textContent = t('scaleApplied')
      scaleStatus.className = 'status ok'
    }
  } catch (err) {
    if (scaleStatus) {
      scaleStatus.textContent = err.message
      scaleStatus.className = 'status warn'
    }
  }
}

if (btnApplyScale) btnApplyScale.addEventListener('click', applyExportScale)

const btnResetColors = document.getElementById('btnResetColors')
if (btnResetColors) {
  btnResetColors.addEventListener('click', () => {
    for (const m of currentMaterials) {
      const avg = m.color || [128, 128, 128]
      m.color = avg.slice()
    }
    buildColorMap()
    applyVertexColors()
  })
}

// ---------- 窗口自适应 ----------
function resize() {
  const w = wrap.clientWidth
  const h = wrap.clientHeight
  camera.aspect = w / h
  camera.updateProjectionMatrix()
  renderer.setSize(w, h)
}

window.addEventListener('resize', resize)

// 初始时适应
setTimeout(resize, 50)

// ---------- 渲染循环 ----------
function animate() {
  requestAnimationFrame(animate)
  controls.update()
  renderer.render(scene, camera)
}
animate()

// ---------- 启动 ----------
initSettingsPanel()
setLightMode(true)
setMode('plain')
loadMcConfig()

// 调试句柄：便于自动化测试与问题排查
window.__l2s = {
  get scene() { return scene },
  get camera() { return camera },
  get renderer() { return renderer },
  get controls() { return controls },
  get grid() { return gridHelper },
  get ground() { return ground },
  get mesh() { return currentMesh },
  get material() { return currentMaterial },
  get mode() { return currentMode },
  get materials() { return currentMaterials },
  settings,
}
