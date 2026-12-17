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

// 分层切片 UI
const sliceRail = document.getElementById('sliceRail')
const sliceTrack = document.getElementById('sliceTrack')
const sliceBand = document.getElementById('sliceBand')
const sliceHandleHigh = document.getElementById('sliceHandleHigh')
const sliceHandleLow = document.getElementById('sliceHandleLow')
const sliceTip = document.getElementById('sliceTip')
const sliceCapHigh = document.getElementById('sliceCapHigh')
const sliceCapLow = document.getElementById('sliceCapLow')
const btnSliceReset = document.getElementById('btnSliceReset')

// FPS HUD（渲染区左下角）
const fpsHud = document.getElementById('fpsHud')
const fpsBadge = document.getElementById('fpsBadge')
const fpsText = document.getElementById('fpsText')
const fpsPopover = document.getElementById('fpsPopover')
const targetFpsInput = document.getElementById('setTargetFps')
const valTargetFps = document.getElementById('valTargetFps')
const fpsRangeHint = document.getElementById('fpsRangeHint')
const btnAutoRotate = document.getElementById('btnAutoRotate')
const hoverBlockId = document.getElementById('hoverBlockId')
const hoverHighlightToggle = document.getElementById('hoverHighlightToggle')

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
  support: false,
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
let currentBlockedMatched = null  // extra blocked blocks actually skipped
// Auto-rotate mimics a jewellery display turntable: the common 2 RPM slow
// setting (30 s per turn), clockwise as seen from above.  It orbits the camera
// with OrbitControls' own rotate-left path, so the grid and ground turn with
// the model exactly like a left-drag.
const AUTO_ROTATE_RPM = 2
const AUTO_ROTATE_RAD_PER_SEC = AUTO_ROTATE_RPM * Math.PI * 2 / 60
let autoRotate = false
let autoRotateLastAt = null
// Hover block readout + green cell outline (GPU id pick, see hover section).
let hoverHighlightEnabled = true
let hoverCell = null           // { x, y, z, id } of the block under the cursor
let pickScene = null
let pickMesh = null
let pickMaterial = null
let pickTarget = null
let pickCamera = null
let hoverInside = false
let hoverDragging = false
let lastHoverClient = null
let hoverLastPickAt = 0
let hoverPickTimer = 0
const HOVER_PICK_MS = 90
// Layer slicing.  The backend emits the triangles one Y layer at a time, so a
// contiguous run of triangles is a contiguous run of layers and the whole
// slice feature is just a moving geometry draw range.
let sliceLayers = null         // [[y, triangleStart, triangleCount], ...] asc
let sliceRange = null          // [minY, maxY] of the whole schematic
let sliceLow = null            // currently visible layers (inclusive)
let sliceHigh = null
let activeBoundary = 'low'     // which rail handle the keyboard edits ('low' | 'high')

function clearModel() {
  if (cutOpen) closeCutPanel()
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
  autoRotateLastAt = null
  currentBlockedMatched = null
  modelBlockSize = null
  if (pickScene && pickMesh) {
    pickScene.remove(pickMesh)
    pickMesh = null
  }
  clearHoverVisual(true)
  sliceLayers = null
  sliceRange = null
  sliceLow = null
  sliceHigh = null
  if (sliceRail) sliceRail.classList.remove('visible', 'full')
  resetAdvExport()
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
      // non-indexed geometry (every STL) has no index buffer to look up
      const a = new THREE.Vector3().fromBufferAttribute(pos, i)
      const b = new THREE.Vector3().fromBufferAttribute(pos, i + 1)
      const c = new THREE.Vector3().fromBufferAttribute(pos, i + 2)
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
    // block-space origin and scale, so the slice can position the grid at the
    // cut plane
    const frameCx = (bb0.min.x + bb0.max.x) / 2
    const frameCz = (bb0.min.z + bb0.max.z) / 2
    const frameMinY = bb0.min.y
    currentMesh.userData.sliceFrame = { minY: frameMinY, scale: placed.scale }
    currentMesh.userData.blockFrame = {
      cx: frameCx, cz: frameCz, minY: frameMinY, scale: placed.scale,
    }
    currentMesh.userData.blockPalette = header.blockPalette || []
    currentMesh.userData.blockCells = mesh.blockCells || null
    currentMesh.userData.blockPaletteIdx = mesh.blockPaletteIdx || null
    currentBlockedMatched = typeof header.blockedCount === 'number' ? header.blockedCount : null
    scene.add(currentMesh)
    currentMaterial = material

    // hover block pick attribute: one block record per triangle's 3 vertices
    if (Array.isArray(header.blockPalette) && header.blockPalette.length &&
        mesh.blockIndices && mesh.blockIndices.length === header.triangleCount &&
        mesh.blockCells && mesh.blockPaletteIdx) {
      const triCount = header.triangleCount
      const recordPerVertex = new Float32Array(triCount * 3)
      for (let t = 0; t < triCount; t++) {
        const rec = mesh.blockIndices[t]
        recordPerVertex[t * 3] = rec
        recordPerVertex[t * 3 + 1] = rec
        recordPerVertex[t * 3 + 2] = rec
      }
      geometry.setAttribute('blockRecord', new THREE.BufferAttribute(recordPerVertex, 1))
      attachBlockPicker(meshObj)
      currentMesh.userData.hoverOutline = buildHoverOutline(placed.scale)
      currentMesh.add(currentMesh.userData.hoverOutline)
    }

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
    setupSlice(header)
  })
}

// ---------- 鼠标指向方块：GPU id 拾取 + 绿色框线 ----------
const _pickSize = new THREE.Vector2()
const _pickColor = new THREE.Color()

function buildHoverOutline(scale) {
  const box = new THREE.BoxGeometry(1, 1, 1)
  const edges = new THREE.EdgesGeometry(box)
  box.dispose()
  const outline = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({
    color: 0x2bff7a,
    transparent: true,
    opacity: 0.95,
    depthTest: false,
    depthWrite: false,
  }))
  outline.name = 'hoverOutline'
  outline.visible = false
  outline.renderOrder = 30
  outline.frustumCulled = false
  outline.userData.baseScale = scale
  return outline
}

function initHoverPicker() {
  if (pickScene) return
  pickScene = new THREE.Scene()
  pickMaterial = new THREE.ShaderMaterial({
    vertexShader: `
      attribute float blockRecord;
      varying float vBlockRecord;
      void main() {
        vBlockRecord = blockRecord;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying float vBlockRecord;
      void main() {
        // record index + 1, packed into RGBA bytes; 0 = background miss
        float v = floor(vBlockRecord + 0.5) + 1.0;
        float b0 = mod(v, 256.0); v = floor(v / 256.0);
        float b1 = mod(v, 256.0); v = floor(v / 256.0);
        float b2 = mod(v, 256.0); v = floor(v / 256.0);
        float b3 = mod(v, 256.0);
        gl_FragColor = vec4(b0, b1, b2, b3) / 255.0;
      }
    `,
    side: THREE.DoubleSide,
    depthTest: true,
    depthWrite: true,
  })
  pickMaterial.toneMapped = false
  pickTarget = new THREE.WebGLRenderTarget(1, 1, {
    minFilter: THREE.NearestFilter,
    magFilter: THREE.NearestFilter,
    depthBuffer: true,
    stencilBuffer: false,
    type: THREE.UnsignedByteType,
    format: THREE.RGBAFormat,
  })
  pickTarget.texture.colorSpace = THREE.NoColorSpace
  pickTarget.texture.generateMipmaps = false
  pickCamera = new THREE.PerspectiveCamera()

  if (hoverHighlightToggle) {
    hoverHighlightEnabled = !!hoverHighlightToggle.checked
    hoverHighlightToggle.addEventListener('change', () => {
      hoverHighlightEnabled = !!hoverHighlightToggle.checked
      updateHoverOutline()
    })
  }

  const canvas = renderer.domElement
  canvas.addEventListener('pointermove', (ev) => {
    hoverInside = true
    lastHoverClient = { x: ev.clientX, y: ev.clientY }
    if (ev.buttons) { clearHoverVisual(); return }
    scheduleHoverPick(ev.clientX, ev.clientY)
  })
  canvas.addEventListener('pointerleave', () => {
    hoverInside = false
    lastHoverClient = null
    clearHoverVisual()
  })
  canvas.addEventListener('pointerdown', () => {
    hoverDragging = true
    clearHoverVisual()
  })
  window.addEventListener('pointerup', (ev) => {
    if (!hoverDragging) return
    hoverDragging = false
    const rect = canvas.getBoundingClientRect()
    if (ev.clientX >= rect.left && ev.clientX < rect.right &&
        ev.clientY >= rect.top && ev.clientY < rect.bottom) {
      hoverInside = true
      lastHoverClient = { x: ev.clientX, y: ev.clientY }
      scheduleHoverPick(ev.clientX, ev.clientY)
    }
  })
  // Camera moves (wheel zoom, auto-rotate) change the block under a stationary
  // cursor; refresh the pick, throttled inside scheduleHoverPick.
  controls.addEventListener('change', () => {
    if (!hoverInside || hoverDragging || !lastHoverClient) return
    scheduleHoverPick(lastHoverClient.x, lastHoverClient.y)
  })
}

function attachBlockPicker(meshObj) {
  if (!pickScene) initHoverPicker()
  if (!pickScene || !meshObj) return
  if (pickMesh) pickScene.remove(pickMesh)
  pickMesh = new THREE.Mesh(meshObj.geometry, pickMaterial)
  pickMesh.frustumCulled = false
  pickScene.add(pickMesh)
  clearHoverVisual()
}

function clearHoverVisual() {
  hoverCell = null
  if (hoverPickTimer) {
    clearTimeout(hoverPickTimer)
    hoverPickTimer = 0
  }
  if (hoverBlockId) hoverBlockId.textContent = '—'
  const outline = currentMesh && currentMesh.userData.hoverOutline
  if (outline) outline.visible = false
}

function updateHoverOutline() {
  const outline = currentMesh && currentMesh.userData.hoverOutline
  const frame = currentMesh && currentMesh.userData.blockFrame
  if (!outline) return
  const show = !!(hoverHighlightEnabled && hoverCell && frame)
  outline.visible = show
  if (!show) return
  outline.position.set(
    (hoverCell.x + 0.5 - frame.cx) * frame.scale,
    (hoverCell.y + 0.5 - frame.minY) * frame.scale,
    (hoverCell.z + 0.5 - frame.cz) * frame.scale,
  )
  outline.scale.setScalar(frame.scale * 1.004)
  outline.updateMatrix()
}

function setHoverCell(cell) {
  if (!cell) {
    clearHoverVisual()
    return
  }
  hoverCell = cell
  if (hoverBlockId) hoverBlockId.textContent = cell.id
  updateHoverOutline()
}

function scheduleHoverPick(clientX, clientY) {
  lastHoverClient = { x: clientX, y: clientY }
  if (!pickMesh || !pickTarget) return
  const now = performance.now()
  const wait = HOVER_PICK_MS - (now - hoverLastPickAt)
  if (wait <= 0) {
    if (hoverPickTimer) { clearTimeout(hoverPickTimer); hoverPickTimer = 0 }
    hoverLastPickAt = now
    pickHoverAt(clientX, clientY)
  } else if (!hoverPickTimer) {
    hoverPickTimer = setTimeout(() => {
      hoverPickTimer = 0
      if (!hoverInside || !lastHoverClient || hoverDragging) return
      hoverLastPickAt = performance.now()
      pickHoverAt(lastHoverClient.x, lastHoverClient.y)
    }, wait)
  }
}

function pickHoverAt(clientX, clientY) {
  if (cutOpen) { clearHoverVisual(); return }
  if (!currentMesh || !pickMesh || !pickTarget || !pickScene || !pickCamera) {
    clearHoverVisual()
    return
  }
  const canvas = renderer.domElement
  const rect = canvas.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return
  if (clientX < rect.left || clientX >= rect.right ||
      clientY < rect.top || clientY >= rect.bottom) {
    clearHoverVisual()
    return
  }
  renderer.getDrawingBufferSize(_pickSize)
  const dw = Math.max(1, Math.floor(_pickSize.x))
  const dh = Math.max(1, Math.floor(_pickSize.y))
  const px = Math.min(dw - 1, Math.max(0, Math.floor((clientX - rect.left) / rect.width * dw)))
  const pyTop = Math.min(dh - 1, Math.max(0, Math.floor((clientY - rect.top) / rect.height * dh)))

  // Same camera, but only the single pixel under the cursor is rendered.
  pickCamera.fov = camera.fov
  pickCamera.aspect = camera.aspect
  pickCamera.near = camera.near
  pickCamera.far = camera.far
  pickCamera.zoom = camera.zoom
  pickCamera.filmOffset = camera.filmOffset
  pickCamera.position.copy(camera.position)
  pickCamera.quaternion.copy(camera.quaternion)
  pickCamera.updateMatrixWorld()
  pickCamera.setViewOffset(dw, dh, px, pyTop, 1, 1)

  currentMesh.updateMatrixWorld()
  currentMesh.matrixWorld.decompose(pickMesh.position, pickMesh.quaternion, pickMesh.scale)
  pickMesh.updateMatrixWorld(true)

  const prevTarget = renderer.getRenderTarget()
  const prevColor = renderer.getClearColor(_pickColor)
  const prevAlpha = renderer.getClearAlpha()
  const buf = new Uint8Array(4)
  try {
    renderer.setRenderTarget(pickTarget)
    renderer.setClearColor(0x000000, 0)
    renderer.render(pickScene, pickCamera)
    renderer.readRenderTargetPixels(pickTarget, 0, 0, 1, 1, buf)
  } finally {
    renderer.setRenderTarget(prevTarget)
    renderer.setClearColor(prevColor, prevAlpha)
  }

  const val = buf[0] + buf[1] * 256 + buf[2] * 65536 + buf[3] * 16777216
  if (!val) {
    clearHoverVisual()
    return
  }
  const rec = val - 1
  const cells = currentMesh.userData.blockCells
  const palIdx = currentMesh.userData.blockPaletteIdx
  const palette = currentMesh.userData.blockPalette || []
  if (!cells || !palIdx || rec < 0 || rec >= palIdx.length || rec * 3 + 2 >= cells.length) {
    clearHoverVisual()
    return
  }
  const id = palette[palIdx[rec]]
  if (!id) {
    clearHoverVisual()
    return
  }
  setHoverCell({
    x: cells[rec * 3], y: cells[rec * 3 + 1], z: cells[rec * 3 + 2], id,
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

  // Optional hover-pick table (servers with block labels):
  //   uint32 recordCount, int32 cells[recordCount*3], uint16 paletteIdx[recordCount],
  //   uint32 triangleBlockCount, uint32 blockRecord[triangleBlockCount]
  let blockIndices = null
  let blockCells = null
  let blockPaletteIdx = null
  if (Array.isArray(header.blockPalette) && header.blockPalette.length && off + 4 <= bytes.byteLength) {
    const recordCount = view.getUint32(off, true)
    off += 4
    if (off + recordCount * 14 + 4 <= bytes.byteLength) {
      blockCells = new Int32Array(recordCount * 3)
      for (let i = 0; i < recordCount * 3; i++) {
        blockCells[i] = view.getInt32(off + i * 4, true)
      }
      off += recordCount * 12
      blockPaletteIdx = new Uint16Array(recordCount)
      for (let i = 0; i < recordCount; i++) {
        blockPaletteIdx[i] = view.getUint16(off + i * 2, true)
      }
      off += recordCount * 2
      const triCount = view.getUint32(off, true)
      off += 4
      if (triCount === header.triangleCount && off + triCount * 4 <= bytes.byteLength) {
        blockIndices = new Uint32Array(triCount)
        for (let i = 0; i < triCount; i++) {
          blockIndices[i] = view.getUint32(off + i * 4, true)
        }
      }
    }
  }
  return {
    header, positions, normals, uvs, faces, issues,
    blockIndices, blockCells, blockPaletteIdx,
  }
}

// ---------- 支撑检查高亮 ----------
// Blocks the backend flagged are drawn with depthTest off so they stay visible
// through the model.  Overhangs only get their exposed underside quad (that is
// the surface the printer has to support), floating islands get the whole box.
const SUPPORT_COLORS = { 0: 0xff3b30, 1: 0xffa726 }

function buildSupportGeometry(cells, cx, cz, minY, scale, wholeBox) {
  // Returns the two geometries plus, for each, the vertex span of every Y layer
  // so the overlay can be sliced with setDrawRange exactly like the model.
  const facePos = []
  const edgePos = []
  const faceLayers = []
  const edgeLayers = []
  let layerY = null
  // local corners of one block, in block units
  const x0 = (x) => (x - cx) * scale
  const x1 = (x) => (x + 1 - cx) * scale
  const y0 = (y) => (y - minY) * scale
  const y1 = (y) => (y + 1 - minY) * scale
  const z0 = (z) => (z - cz) * scale
  const z1 = (z) => (z + 1 - cz) * scale

  for (const [x, y, z] of cells) {
    if (y !== layerY) {
      layerY = y
      faceLayers.push({ y, start: facePos.length / 3 })
      edgeLayers.push({ y, start: edgePos.length / 3 })
    }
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

  const closeRanges = (ranges, total) => {
    for (let i = 0; i < ranges.length; i++) {
      const next = i + 1 < ranges.length ? ranges[i + 1].start : total
      ranges[i].count = next - ranges[i].start
    }
    return ranges
  }

  const faces = new THREE.BufferGeometry()
  faces.setAttribute('position', new THREE.Float32BufferAttribute(facePos, 3))
  faces.computeVertexNormals()

  const edges = new THREE.BufferGeometry()
  edges.setAttribute('position', new THREE.Float32BufferAttribute(edgePos, 3))
  return {
    faces,
    edges,
    faceLayers: closeRanges(faceLayers, facePos.length / 3),
    edgeLayers: closeRanges(edgeLayers, edgePos.length / 3),
  }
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
  // layer-major, so each bucket has contiguous vertex runs per Y level
  buckets[0].sort((a, b) => a[1] - b[1] || a[0] - b[0] || a[2] - b[2])
  buckets[1].sort((a, b) => a[1] - b[1] || a[0] - b[0] || a[2] - b[2])

  const parts = []
  for (const kind of [0, 1]) {
    const cells = buckets[kind]
    if (!cells.length) continue
    const color = SUPPORT_COLORS[kind]
    const floating = kind === 0
    const { faces, edges, faceLayers, edgeLayers } =
      buildSupportGeometry(cells, cx, cz, minY, scale, floating)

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
    fill.userData.layers = faceLayers
    lines.userData.layers = edgeLayers
    fill.renderOrder = 20
    lines.renderOrder = 21
    fill.frustumCulled = false
    lines.frustumCulled = false
    group.add(fill)
    group.add(lines)
    parts.push(fill, lines)
  }
  group.userData.parts = parts
  return group
}

// Clip the support overlay to the same layer interval as the model.
function applySupportSlice(low, high) {
  const parts = currentSupport && currentSupport.userData.parts
  if (!parts) return
  for (const part of parts) {
    const layers = part.userData.layers
    if (!layers || !layers.length) continue
    let first = null
    let last = null
    for (const layer of layers) {
      if (first === null && layer.y >= low) first = layer
      if (layer.y <= high) last = layer
    }
    if (!first || !last || last.y < first.y) {
      part.geometry.setDrawRange(0, 0)
      continue
    }
    const start = first.start
    const end = last.start + last.count
    part.geometry.setDrawRange(start, end - start)
  }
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

// ---------- 分层切片 ----------
// Minecraft Y is the three.js Y axis here (the mesh is built with the block's
// y added to the vertex y and `placeModel` only scales/translates), so "layers"
// are horizontal slabs and the rail runs top = highest Y.

function setupSlice(header) {
  const raw = Array.isArray(header?.layers) ? header.layers : []
  const range = Array.isArray(header?.layerRange) ? header.layerRange : null

  if (!raw.length || !range || range[1] < range[0]) {
    sliceLayers = null
    sliceRange = null
    if (sliceRail) sliceRail.classList.remove('visible', 'full')
    return
  }

  let start = 0
  sliceLayers = raw.map(([y, count]) => {
    const entry = [y, start, count]
    start += count
    return entry
  })
  // The region can be taller than the build; the rail should only span the
  // layers that actually contain blocks.
  sliceRange = [sliceLayers[0][0], sliceLayers[sliceLayers.length - 1][0]]
  sliceLow = sliceRange[0]
  sliceHigh = sliceRange[1]

  if (sliceCapHigh) sliceCapHigh.textContent = 'Y ' + sliceRange[1]
  if (sliceCapLow) sliceCapLow.textContent = 'Y ' + sliceRange[0]
  if (sliceRail) sliceRail.classList.add('visible')
  applySlice(sliceLow, sliceHigh)
}

// Map a world Y boundary onto the rail (0% = top).  The top edge of layer y is
// y + 1, the bottom edge of the lowest layer is minY.
function slicePct(y) {
  const [lo, hi] = sliceRange
  const total = Math.max(1, hi + 1 - lo)
  return 100 * ((hi + 1) - y) / total
}

function applySlice(low, high) {
  if (!sliceRange) return
  const [lo, hi] = sliceRange
  low = Math.max(lo, Math.min(low, high))
  high = Math.min(hi, Math.max(low, high))
  sliceLow = low
  sliceHigh = high
  clearHoverVisual()

  const mesh = currentMesh && currentMesh.userData.mesh
  if (mesh && sliceLayers && sliceLayers.length) {
    let first = null
    let last = null
    for (const layer of sliceLayers) {
      if (first === null && layer[0] >= low) first = layer
      if (layer[0] <= high) last = layer
    }
    if (first && last && last[0] >= first[0]) {
      const startVertex = first[1] * 3
      const endVertex = (last[1] + last[2]) * 3
      mesh.geometry.setDrawRange(startVertex, endVertex - startVertex)
    } else {
      mesh.geometry.setDrawRange(0, 0)
    }
  }

  applySupportSlice(low, high)

  // keep the grid/ground under the visible slab, so a slice does not look like
  // it is hovering in mid-air
  const frame = currentMesh && currentMesh.userData.sliceFrame
  if (frame) {
    const y = Math.max(0, (sliceLow - frame.minY) * frame.scale)
    gridHelper.position.y = y
    ground.position.y = y - 0.005
  }

  updateSliceUI()
}

function updateSliceUI() {
  if (!sliceRange) return
  const top = slicePct(sliceHigh + 1)
  const bottom = slicePct(sliceLow)
  if (sliceHandleHigh) sliceHandleHigh.style.top = top + '%'
  if (sliceHandleLow) sliceHandleLow.style.top = bottom + '%'
  if (sliceBand) {
    sliceBand.style.top = top + '%'
    sliceBand.style.height = Math.max(0, bottom - top) + '%'
  }
  if (sliceTip) sliceTip.style.top = ((top + bottom) / 2) + '%'

  const isFull = sliceLow <= sliceRange[0] && sliceHigh >= sliceRange[1]
  if (sliceRail) sliceRail.classList.toggle('full', isFull)
  if (sliceTip) {
    sliceTip.textContent = t('sliceTip')
      .replace('{low}', String(sliceLow))
      .replace('{high}', String(sliceHigh))
      .replace('{n}', String(sliceHigh - sliceLow + 1))
  }
  syncAdvInputs()
  updateAdvInfo()
}

function resetSlice() {
  if (!sliceRange) return
  applySlice(sliceRange[0], sliceRange[1])
}

// The rail remembers which handle was activated last; keyboard arrows move
// that boundary by one layer and never let it cross the other boundary or the
// model's layer range.
function setActiveBoundary(which) {
  if (which !== 'low' && which !== 'high') return
  activeBoundary = which
  if (sliceHandleLow) sliceHandleLow.classList.toggle('active', which === 'low')
  if (sliceHandleHigh) sliceHandleHigh.classList.toggle('active', which === 'high')
}

function nudgeSlice(delta) {
  if (!sliceRange) return
  if (activeBoundary === 'low') {
    const next = Math.min(sliceHigh, Math.max(sliceRange[0], sliceLow + delta))
    applySlice(next, sliceHigh)
  } else {
    const next = Math.max(sliceLow, Math.min(sliceRange[1], sliceHigh + delta))
    applySlice(sliceLow, next)
  }
}

function initSliceRail() {
  if (!sliceTrack || !sliceRail) return
  let drag = null
  setActiveBoundary(activeBoundary)

  const boundaryAt = (ev) => {
    const rect = sliceTrack.getBoundingClientRect()
    const pos = Math.min(1, Math.max(0, (ev.clientY - rect.top) / Math.max(1, rect.height)))
    const [lo, hi] = sliceRange
    return Math.round((hi + 1) - pos * (hi + 1 - lo))
  }

  const begin = (mode, ev) => {
    if (!sliceRange) return
    ev.preventDefault()
    ev.stopPropagation()
    if (mode === 'low' || mode === 'high') setActiveBoundary(mode)
    drag = { mode, from: boundaryAt(ev), low: sliceLow, high: sliceHigh }
    if (sliceTrack.focus) {
      try { sliceTrack.focus({ preventScroll: true }) } catch (err) { sliceTrack.focus() }
    }
    if (ev.currentTarget.setPointerCapture) ev.currentTarget.setPointerCapture(ev.pointerId)
  }

  // Keyboard: arrows move the last activated boundary (clamped in nudgeSlice).
  registerKeyboardSlider(sliceTrack, nudgeSlice)
  sliceTrack.addEventListener('keydown', (ev) => {
    if (!sliceRange || ev.altKey || ev.ctrlKey || ev.metaKey) return
    const dir = (ev.key === 'ArrowUp' || ev.key === 'ArrowRight') ? 1
      : (ev.key === 'ArrowDown' || ev.key === 'ArrowLeft') ? -1 : 0
    if (!dir) return
    ev.preventDefault()
    nudgeSlice(dir)
  })

  if (sliceHandleLow) sliceHandleLow.addEventListener('pointerdown', (ev) => begin('low', ev))
  if (sliceHandleHigh) sliceHandleHigh.addEventListener('pointerdown', (ev) => begin('high', ev))
  if (sliceBand) sliceBand.addEventListener('pointerdown', (ev) => begin('band', ev))

  // clicking the bare track jumps the closer boundary to the click, and the
  // same press keeps dragging it
  sliceTrack.addEventListener('pointerdown', (ev) => {
    if (!sliceRange || ev.target !== sliceTrack) return
    const y = boundaryAt(ev)
    const dLow = Math.abs(y - sliceLow)
    const dHigh = Math.abs(y - (sliceHigh + 1))
    const mode = dLow <= dHigh ? 'low' : 'high'
    begin(mode, ev)
    if (mode === 'low') applySlice(Math.min(y, sliceHigh), sliceHigh)
    else applySlice(sliceLow, Math.max(y - 1, sliceLow))
  })

  window.addEventListener('pointermove', (ev) => {
    if (!drag || !sliceRange) return
    const y = boundaryAt(ev)
    if (drag.mode === 'low') {
      applySlice(Math.min(y, sliceHigh), sliceHigh)
    } else if (drag.mode === 'high') {
      // the upper handle rides on the boundary *above* the last visible layer
      applySlice(sliceLow, Math.max(y - 1, sliceLow))
    } else {
      const span = drag.high - drag.low
      let low = drag.low + (y - drag.from)
      let high = drag.high + (y - drag.from)
      if (low < sliceRange[0]) { low = sliceRange[0]; high = low + span }
      if (high > sliceRange[1]) { high = sliceRange[1]; low = high - span }
      applySlice(low, high)
    }
  })

  const end = () => { drag = null }
  window.addEventListener('pointerup', end)
  window.addEventListener('pointercancel', end)

  sliceTrack.addEventListener('dblclick', resetSlice)
  if (btnSliceReset) btnSliceReset.addEventListener('click', resetSlice)
}

// ---------- 屏蔽更多方块（浏览器 Cookie 持久化）----------
const BLOCKED_COOKIE = 'l2s_blocked_blocks'

function normalizeBlockId(raw) {
  const text = String(raw || '').trim().toLowerCase()
  if (!text || text.startsWith('#')) return ''
  const id = text.includes(':') ? text : 'minecraft:' + text
  // Pre-1.13 name for the grass block; the hint documents `grass`.
  return id === 'minecraft:grass' ? 'minecraft:grass_block' : id
}

function parseBlockedText(text) {
  const seen = new Set()
  const list = []
  for (const part of String(text || '').split(/[\n,;]+/)) {
    const id = normalizeBlockId(part)
    if (id && !seen.has(id)) {
      seen.add(id)
      list.push(id)
    }
  }
  return list
}

function readBlockedCookie() {
  try {
    for (const part of (document.cookie || '').split(';')) {
      const item = part.trim()
      const eq = item.indexOf('=')
      if (eq < 0) continue
      if (item.slice(0, eq) === BLOCKED_COOKIE) {
        return parseBlockedText(decodeURIComponent(item.slice(eq + 1)))
      }
    }
  } catch (err) { /* malformed cookie: ignore */ }
  return []
}

function writeBlockedCookie(list) {
  if (list && list.length) {
    const value = encodeURIComponent(list.join('\n'))
    document.cookie = `${BLOCKED_COOKIE}=${value}; max-age=31536000; path=/; SameSite=Lax`
  } else {
    document.cookie = `${BLOCKED_COOKIE}=; max-age=0; path=/; SameSite=Lax`
  }
}

let blockedBlocks = readBlockedCookie()
let blockedBusy = false

function blockedField(form) {
  if (blockedBlocks.length) form.append('blocked', blockedBlocks.join('\n'))
}

function initBlockedPanel() {
  const input = document.getElementById('blockedListInput')
  const btnSave = document.getElementById('btnSaveBlocked')
  const btnClear = document.getElementById('btnClearBlocked')
  const status = document.getElementById('blockedStatus')
  if (input) input.value = blockedBlocks.join('\n')
  const setStatus = (text, kind) => {
    if (!status) return
    status.textContent = text
    status.className = 'status' + (kind ? ' ' + kind : '')
  }
  const apply = async (list, okText) => {
    if (blockedBusy) return
    blockedBusy = true
    blockedBlocks = list
    writeBlockedCookie(list)
    if (input) input.value = list.join('\n')
    try {
      if (currentFile) {
        setStatus(t('applyingBlocks'), '')
        currentStlData = null
        await uploadLitematic(currentFile)
      }
      if (list.length && typeof currentBlockedMatched === 'number') {
        if (currentBlockedMatched > 0) {
          setStatus(t('blockedSavedCount').replace('{n}', String(currentBlockedMatched)), 'ok')
        } else {
          setStatus(t('blockedNoMatch'), 'warn')
        }
      } else {
        setStatus(okText, 'ok')
      }
    } finally {
      blockedBusy = false
    }
  }
  if (btnSave) btnSave.addEventListener('click', () => {
    apply(parseBlockedText(input ? input.value : ''), t('blockedSaved'))
  })
  if (btnClear) btnClear.addEventListener('click', () => {
    apply([], t('blockedCleared'))
  })
}

// ---------- 导出范围询问（局部切片时）----------
let exportChoiceResolve = null

function exportErrorMessage(code) {
  if (code === 'empty_layer_range' || code === 'empty_model') return t('errEmptyModel')
  if (code === 'schematic_too_large') return t('errTooLarge')
  if (code === 'minecraft_not_configured') return t('errMcNotConfigured')
  return code
}

function askExportScope(kind) {
  const r = currentRange()
  if (!r || r.full) return Promise.resolve('all')
  const modal = document.getElementById('exportModal')
  const msg = document.getElementById('exportModalMsg')
  if (!modal) return Promise.resolve('preview')
  if (msg) {
    msg.textContent = t('exportChoiceMsg')
      .replace('{low}', String(r.low))
      .replace('{high}', String(r.high))
      .replace('{n}', String(r.layers))
      .replace('{kind}', kind === '3mf' ? '3MF' : 'STL')
  }
  modal.hidden = false
  const defaultBtn = document.getElementById('btnExportAll')
  if (defaultBtn) {
    try { defaultBtn.focus({ preventScroll: true }) } catch (err) { defaultBtn.focus() }
  }
  return new Promise(resolve => { exportChoiceResolve = resolve })
}

function closeExportModal(choice) {
  const modal = document.getElementById('exportModal')
  if (modal) modal.hidden = true
  const resolve = exportChoiceResolve
  exportChoiceResolve = null
  if (resolve) resolve(choice)
}

function initExportModal() {
  const modal = document.getElementById('exportModal')
  if (!modal) return
  const on = (id, choice) => {
    const el = document.getElementById(id)
    if (el) el.addEventListener('click', () => closeExportModal(choice))
  }
  on('btnExportAll', 'all')
  on('btnExportPreview', 'preview')
  on('btnExportCancel', null)
  modal.addEventListener('pointerdown', (ev) => {
    if (ev.target === modal) closeExportModal(null)
  })
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && !modal.hidden) {
      ev.preventDefault()
      closeExportModal(null)
    }
  })
}

function triggerDownload(blob, name) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function rangeSuffix(r) {
  return `_y${r.low}-${r.high}`
}

// ---------- 高级导出（按层范围）----------
// The advanced export shares the slice range with the rail: what you see is
// what you export.  The top bar download buttons keep exporting the full model.
let advMinInput = null
let advMaxInput = null
let advInfo = null
let rangeStatus = null

function initAdvExport() {
  advMinInput = document.getElementById('exportLayerMin')
  advMaxInput = document.getElementById('exportLayerMax')
  advInfo = document.getElementById('exportLayerInfo')
  rangeStatus = document.getElementById('rangeStatus')

  const commit = () => {
    if (!sliceRange) return
    const low = parseInt(advMinInput?.value, 10)
    const high = parseInt(advMaxInput?.value, 10)
    applySlice(
      Number.isFinite(low) ? low : sliceRange[0],
      Number.isFinite(high) ? high : sliceRange[1],
    )
  }
  if (advMinInput) advMinInput.addEventListener('change', commit)
  if (advMaxInput) advMaxInput.addEventListener('change', commit)

  const btnReset = document.getElementById('btnRangeReset')
  if (btnReset) btnReset.addEventListener('click', resetSlice)

  const btnStl = document.getElementById('btnExportRangeStl')
  if (btnStl) btnStl.addEventListener('click', () => exportLayerRange('stl'))
  const btn3mf = document.getElementById('btnExportRange3mf')
  if (btn3mf) btn3mf.addEventListener('click', () => exportLayerRange('3mf'))
}

function syncAdvInputs() {
  if (!sliceRange) return
  if (advMinInput) advMinInput.value = sliceLow
  if (advMaxInput) advMaxInput.value = sliceHigh
}

function resetAdvExport() {
  if (advMinInput) advMinInput.value = ''
  if (advMaxInput) advMaxInput.value = ''
  if (advInfo) advInfo.textContent = '-'
  if (rangeStatus) { rangeStatus.textContent = ''; rangeStatus.className = 'status' }
}

function currentRange() {
  if (!sliceRange) return null
  const isFull = sliceLow <= sliceRange[0] && sliceHigh >= sliceRange[1]
  return { low: sliceLow, high: sliceHigh, layers: sliceHigh - sliceLow + 1, full: isFull }
}

function updateAdvInfo() {
  if (!advInfo || !sliceRange) return
  const r = currentRange()
  if (!r) { advInfo.textContent = '-'; return }
  const mm = (r.layers * (Number(unitMm) || 10)).toFixed(1)
  advInfo.textContent = t('rangeInfo')
    .replace('{low}', String(r.low))
    .replace('{high}', String(r.high))
    .replace('{n}', String(r.layers))
    .replace('{mm}', mm)
}

async function exportLayerRange(kind) {
  if (!currentFile) {
    alert(t('errNoModel'))
    return
  }
  const r = currentRange()
  const form = new FormData()
  form.append('file', currentFile)
  blockedField(form)
  if (r && !r.full) {
    form.append('layer_min', String(r.low))
    form.append('layer_max', String(r.high))
  }
  seatField(form)

  const url = kind === '3mf' ? '/api/export/3mf' : '/convert'
  const ext = kind === '3mf' ? '.3mf' : '.stl'
  if (rangeStatus) {
    rangeStatus.textContent = t('exporting')
    rangeStatus.className = 'status'
  }
  setLoading(true)
  try {
    const resp = await fetch(url, { method: 'POST', body: form })
    if (!resp.ok) {
      const text = await resp.text()
      let message = text
      try {
        const parsed = JSON.parse(text)
        message = parsed.error || text
      } catch (err) { /* plain text response */ }
      if (message === 'empty_layer_range') message = t('errEmptyRange')
      if (message === 'schematic_too_large') message = t('errTooLarge')
      throw new Error(message)
    }
    const blob = await resp.blob()
    const suffix = (r && !r.full) ? `_y${r.low}-${r.high}` : ''
    const downloadName = modelStem(currentFile.name) + suffix + ext
    const objUrl = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = objUrl
    a.download = downloadName
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(objUrl)
    if (rangeStatus) {
      rangeStatus.textContent = `${t('exported')} · ${downloadName}`
      rangeStatus.className = 'status ok'
    }
  } catch (err) {
    if (rangeStatus) {
      rangeStatus.textContent = err.message
      rangeStatus.className = 'status warn'
    }
  } finally {
    setLoading(false)
  }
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
  updateAdvInfo()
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

// ---------- 滑杆键盘操作 ----------
// Every range slider supports arrow keys (plus PageUp/PageDown/Home/End) and
// clamps to its own min/max.  The last slider the user touched stays reachable
// from the keyboard even after clicking the empty canvas (focus falls to body).
const sliderKeyHandlers = new Map()
let lastActiveSlider = null

function registerKeyboardSlider(el, handler) {
  if (!el) return
  sliderKeyHandlers.set(el, handler)
  const activate = () => { lastActiveSlider = el }
  el.addEventListener('focus', activate)
  el.addEventListener('pointerdown', activate)
}

function rangeStepInfo(el) {
  const min = parseFloat(el.min)
  const max = parseFloat(el.max)
  const step = parseFloat(el.step)
  return {
    min: Number.isFinite(min) ? min : 0,
    max: Number.isFinite(max) ? max : 100,
    step: Number.isFinite(step) && step > 0 ? step : 1,
    decimals: (String(el.step).split('.')[1] || '').length,
  }
}

function setRangeValue(el, value) {
  const info = rangeStepInfo(el)
  const clamped = Math.min(info.max, Math.max(info.min, value))
  const next = parseFloat(clamped.toFixed(info.decimals))
  if (parseFloat(el.value) === next) return
  el.value = String(next)
  el.dispatchEvent(new Event('input', { bubbles: true }))
}

function bindRangeKeyboard(el) {
  registerKeyboardSlider(el, (dir) => {
    const info = rangeStepInfo(el)
    setRangeValue(el, parseFloat(el.value) + dir * info.step)
  })
  el.addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const info = rangeStepInfo(el)
    const cur = parseFloat(el.value)
    if (e.key === 'ArrowRight' || e.key === 'ArrowUp') {
      e.preventDefault(); setRangeValue(el, cur + info.step)
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') {
      e.preventDefault(); setRangeValue(el, cur - info.step)
    } else if (e.key === 'PageUp') {
      e.preventDefault(); setRangeValue(el, cur + info.step * 10)
    } else if (e.key === 'PageDown') {
      e.preventDefault(); setRangeValue(el, cur - info.step * 10)
    } else if (e.key === 'Home') {
      e.preventDefault(); setRangeValue(el, info.min)
    } else if (e.key === 'End') {
      e.preventDefault(); setRangeValue(el, info.max)
    }
  })
  // let the custom keyboard handler drive the value instead of the native
  // range default, so clamping and the input event are identical everywhere
  el.addEventListener('keydown', (e) => {
    if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End'].includes(e.key)) {
      e.stopPropagation()
    }
  })
}

function initKeyboardSliders() {
  document.querySelectorAll('input[type="range"]').forEach(bindRangeKeyboard)
  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return
    if (e.target !== document.body) return   // focused controls handle their own keys
    const dir = (e.key === 'ArrowRight' || e.key === 'ArrowUp') ? 1
      : (e.key === 'ArrowLeft' || e.key === 'ArrowDown') ? -1 : 0
    if (!dir || !lastActiveSlider) return
    const handler = sliderKeyHandlers.get(lastActiveSlider)
    if (!handler) return
    e.preventDefault()
    handler(dir)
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

  // Support check: the main toolbar button is the primary toggle; the panel
  // checkbox mirrors it.  Off by default.
  const supportCheckbox = document.getElementById('setSupport')
  if (supportCheckbox) {
    supportCheckbox.checked = settings.support
    supportCheckbox.addEventListener('change', () => applySupportVisibility(supportCheckbox.checked))
  }
  const btnSupportToggle = document.getElementById('btnSupportToggle')
  if (btnSupportToggle) {
    btnSupportToggle.addEventListener('click', () => applySupportVisibility(!settings.support))
  }
  applySupportVisibility(settings.support)
  if (btnAutoRotate) {
    btnAutoRotate.addEventListener('click', () => setAutoRotate(!autoRotate))
  }

  const bg = document.getElementById('setBgColor')
  if (bg) {
    bg.value = settings.bgColor
    bg.addEventListener('input', () => {
      settings.bgColor = bg.value
      renderer.setClearColor(settings.bgColor)
    })
  }

  // the cached STL behind the download button was generated with the old
  // seating setting, so regenerate it when the toggle flips
  const seatToggle = document.getElementById('setSeatBed')
  if (seatToggle) seatToggle.addEventListener('change', () => { refreshStl() })

  document.querySelectorAll('.mode-btn').forEach(btn => {
    btn.addEventListener('click', () => setMode(btn.dataset.mode))
  })

  const panel = document.getElementById('settingsPanel')
  const btnOpen = document.getElementById('btnSettings')
  const btnClose = document.getElementById('btnCloseSettings')
  // The panel is an overlay above the canvas now, so opening or closing it
  // never changes the canvas size and needs no resize.
  if (btnOpen) btnOpen.addEventListener('click', () => {
    const open = panel.classList.toggle('open')
    btnOpen.setAttribute('aria-expanded', String(open))
    if (open && cutOpen) closeCutPanel()
  })
  if (btnClose) btnClose.addEventListener('click', () => {
    panel.classList.remove('open')
    if (btnOpen) btnOpen.setAttribute('aria-expanded', 'false')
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
      applySupportVisibility(settings.support)
    })
  }
}

function applyAllSettingsToUI() {
  const map = {
    setRoughness: 'roughness', setMetalness: 'metalness', setExposure: 'exposure',
    setAmbient: 'ambient', setKeyLight: 'keyLight', setFillLight: 'fill',
    setRimLight: 'rim', setShadows: 'shadows', setGrid: 'grid',
    setGround: 'ground', setWireframe: 'wireframe', setSupport: 'support',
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

function setAutoRotate(on) {
  autoRotate = !!on
  autoRotateLastAt = null
  if (btnAutoRotate) {
    btnAutoRotate.classList.toggle('active', autoRotate)
    btnAutoRotate.setAttribute('aria-pressed', String(autoRotate))
  }
}

// Orbit the camera around controls.target by `angle` radians using the same
// spherical-theta step as OrbitControls' own rotate-left (left mouse drag).
// The grid and ground turn with the model because the camera moves, and the
// angle is applied once per rendered frame from real elapsed time.
const _orbitOffset = new THREE.Vector3()
const _orbitSpherical = new THREE.Spherical()
function orbitCameraLeft(angle) {
  if (!Number.isFinite(angle) || angle === 0) return
  _orbitOffset.copy(camera.position).sub(controls.target)
  _orbitSpherical.setFromVector3(_orbitOffset)
  _orbitSpherical.theta -= angle
  _orbitOffset.setFromSpherical(_orbitSpherical)
  camera.position.copy(controls.target).add(_orbitOffset)
  camera.lookAt(controls.target)
}

function applySupportVisibility(on) {
  settings.support = !!on
  if (currentSupport) currentSupport.visible = settings.support
  const btn = document.getElementById('btnSupportToggle')
  if (btn) {
    btn.classList.toggle('active', settings.support)
    btn.setAttribute('aria-pressed', String(settings.support))
  }
  const cb = document.getElementById('setSupport')
  if (cb) cb.checked = settings.support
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

// Above this many triangles the plain STL is fetched on demand instead of
// during the upload, because building it a second time roughly doubles the
// wait on a large blueprint.
const EAGER_STL_TRIANGLES = 2000000

function triangleCount() {
  // currentMesh is a Group; the geometry sits on its first child
  const mesh = currentMesh && currentMesh.userData.mesh
  const pos = mesh && mesh.geometry && mesh.geometry.attributes.position
  return pos ? pos.count / 3 : 0
}

// .litematic and both .schematic flavours all become a model the same way.
const BLUEPRINT_RE = /\.(litematic|schematic|schem)$/i

function modelStem(name) {
  return name.replace(BLUEPRINT_RE, '')
}

// Error bodies from the backend are JSON ({"error": "..."}) or plain text.
async function errorCode(resp) {
  const text = await resp.text()
  try {
    const parsed = JSON.parse(text)
    return parsed.error || text
  } catch (err) {
    return text
  }
}

// Every export drops the part onto Y = 0 unless the user opts out, so slicers
// never see a model floating at its schematic height.
function seatField(form) {
  const el = document.getElementById('setSeatBed')
  if (el && !el.checked) form.append('seat', '0')
}

async function uploadLitematic(file) {
  setLoading(true)
  try {
    const formData = new FormData()
    formData.append('file', file)
    blockedField(formData)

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

    if (meshResp && !meshResp.ok) {
      const code = await errorCode(meshResp)
      if (code === 'schematic_too_large' || code === 'empty_model') throw new Error(code)
      meshResp = null        // any other failure: fall back to the plain STL
    }

    if (meshResp && meshResp.ok) {
      const zipBlob = await meshResp.blob()
      const name = modelStem(file.name) + '.stl'
      await loadMesh(await zipBlob.arrayBuffer(), name)
      currentStlName = name
      // Fetching the plain STL up front keeps the download button instant, but
      // it is a second full build of the same schematic.  On a blueprint with
      // millions of triangles that doubles the load time and parks hundreds of
      // megabytes in a Blob, so those wait until the download is clicked.
      if (triangleCount() <= EAGER_STL_TRIANGLES) await refreshStl(file)
      return
    }

    seatField(formData)
    const resp = await fetch('/convert', { method: 'POST', body: formData })
    if (!resp.ok) {
      throw new Error(await errorCode(resp))
    }
    const blob = await resp.blob()
    currentStlData = blob
    currentStlName = modelStem(file.name) + '.stl'
    loadSTL(await blob.arrayBuffer(), currentStlName)
  } catch (err) {
    const message = exportErrorMessage(err.message)
    alert(t('errLitematic') + message)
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
btnDownload.addEventListener('click', async () => {
  if (!currentFile) {
    // A locally opened STL has no schematic behind it, so it is its own full model.
    if (!currentStlData) {
      alert(t('errNoModel'))
      return
    }
    triggerDownload(currentStlData, currentStlName)
    return
  }

  const scope = await askExportScope('stl')
  if (!scope) return
  const r = currentRange()
  if (scope === 'preview' && r && !r.full) {
    setLoading(true)
    try {
      const form = new FormData()
      form.append('file', currentFile)
      form.append('layer_min', String(r.low))
      form.append('layer_max', String(r.high))
      seatField(form)
      blockedField(form)
      const resp = await fetch('/convert', { method: 'POST', body: form })
      if (!resp.ok) throw new Error(exportErrorMessage(await errorCode(resp)))
      const blob = await resp.blob()
      triggerDownload(blob, modelStem(currentFile.name) + rangeSuffix(r) + '.stl')
    } catch (err) {
      alert(t('errLitematic') + err.message)
    } finally {
      setLoading(false)
    }
    return
  }

  // A large blueprint defers the plain STL until now, so build it on demand.
  if (!currentStlData) await refreshStl()
  if (!currentStlData) {
    alert(t('errNoModel'))
    return
  }
  triggerDownload(currentStlData, currentStlName)
})

btnDownload3mf.addEventListener('click', async () => {
  if (!currentFile) {
    alert(t('errNoModel'))
    return
  }
  const scope = await askExportScope('3mf')
  if (!scope) return
  const r = currentRange()
  const partial = scope === 'preview' && r && !r.full
  setLoading(true)
  try {
    const formData = new FormData()
    formData.append('file', currentFile)
    if (partial) {
      formData.append('layer_min', String(r.low))
      formData.append('layer_max', String(r.high))
    }
    seatField(formData)
    blockedField(formData)
    const resp = await fetch('/api/export/3mf', { method: 'POST', body: formData })
    if (!resp.ok) {
      throw new Error(exportErrorMessage(await errorCode(resp)))
    }
    const blob = await resp.blob()
    triggerDownload(blob, modelStem(currentFile.name)
      + (partial ? rangeSuffix(r) : '') + '.3mf')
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
  } else if (BLUEPRINT_RE.test(file.name)) {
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
  updateSliceUI()
  updateAdvInfo()
  updateFpsHud()
  if (cutOpen) renderCutPanel()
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

async function refreshStl(file) {
  const source = file || currentFile
  if (!source) return
  setLoading(true)
  try {
    const form = new FormData()
    form.append('file', source)
    seatField(form)
    blockedField(form)
    const resp = await fetch('/convert', { method: 'POST', body: form })
    if (resp.ok) {
      currentStlData = await resp.blob()
      currentStlName = modelStem(source.name) + '.stl'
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

// ---------- 帧率显示与限帧 ----------
const FPS_MIN = 10
const FPS_FINE_MAX = 120
const FPS_DEFAULT = 60
// 10–120 every 1 FPS (precise), then coarse exponential steps, then unlimited.
const FPS_COARSE = [
  125, 130, 140, 150, 160, 170, 180, 190, 200, 215, 230, 250, 270, 290, 320,
  350, 380, 420, 460, 500, 550, 600, 700, 800, 900, 1000, 1200, 1400, 1600,
  1800, 2000, 2400, 2800, 3200, 3600, 4000, 5000, 6000, 7000, 8000, 9000, 10000,
]
const FPS_VALUES = (() => {
  const values = []
  for (let v = FPS_MIN; v <= FPS_FINE_MAX; v++) values.push(v)
  for (const v of FPS_COARSE) values.push(v)
  values.push(Infinity)        // unlimited: render on every animation frame
  return values
})()
let targetFps = FPS_DEFAULT
let measuredFps = 0
let nextRenderAt = 0
let fpsWindowStart = 0
let fpsWindowFrames = 0

function fpsLabel(value) {
  return Number.isFinite(value) ? String(value) : '∞'
}

// The slider's raw value is an index into FPS_VALUES: 111 fine steps cover
// 10–120, the list then thins out exponentially up to 10000, ending at ∞.
function fpsIndexFor(value) {
  const num = Number.isFinite(value) ? value : Infinity
  if (!Number.isFinite(num)) return FPS_VALUES.length - 1
  let best = 0
  let bestDiff = Infinity
  for (let i = 0; i < FPS_VALUES.length; i++) {
    const v = FPS_VALUES[i]
    if (!Number.isFinite(v)) break
    const diff = Math.abs(v - num)
    if (diff < bestDiff) { best = i; bestDiff = diff }
  }
  return best
}

function updateFpsHud() {
  const label = fpsLabel(targetFps)
  const cur = measuredFps > 0 ? String(Math.round(measuredFps)) : '--'
  if (fpsText) fpsText.textContent = t('fpsHud').replace('{cur}', cur).replace('{target}', label)
  if (valTargetFps) valTargetFps.textContent = label
  if (fpsRangeHint) fpsRangeHint.textContent = t('fpsRange')
  if (targetFpsInput) {
    targetFpsInput.min = '0'
    targetFpsInput.max = String(FPS_VALUES.length - 1)
    targetFpsInput.step = '1'
    targetFpsInput.value = String(fpsIndexFor(targetFps))
    targetFpsInput.setAttribute('aria-valuetext', label)
  }
}

function setTargetFps(value) {
  if (value === Infinity || value === 'unlimited' || value === null) {
    targetFps = Infinity
  } else {
    const num = Number(value)
    if (!Number.isFinite(num)) return
    targetFps = FPS_VALUES[fpsIndexFor(Math.max(FPS_MIN, num))]
  }
  nextRenderAt = 0
  updateFpsHud()
}

function initFpsHud() {
  updateFpsHud()
  if (targetFpsInput) {
    targetFpsInput.addEventListener('input', () => {
      const idx = Math.max(0, Math.min(FPS_VALUES.length - 1,
        parseInt(targetFpsInput.value, 10) || 0))
      targetFps = FPS_VALUES[idx]
      nextRenderAt = 0
      updateFpsHud()
    })
  }
  if (fpsBadge) {
    fpsBadge.addEventListener('click', (ev) => {
      ev.stopPropagation()
      const open = fpsPopover.hidden
      fpsPopover.hidden = !open
      fpsBadge.setAttribute('aria-expanded', String(open))
    })
  }
  document.addEventListener('pointerdown', (ev) => {
    if (!fpsHud || !fpsPopover || fpsPopover.hidden) return
    if (!fpsHud.contains(ev.target)) {
      fpsPopover.hidden = true
      fpsBadge.setAttribute('aria-expanded', 'false')
    }
  })
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && fpsPopover && !fpsPopover.hidden) {
      fpsPopover.hidden = true
      fpsBadge.setAttribute('aria-expanded', 'false')
    }
  })
}

// ---------- 渲染循环 ----------
function animate(now) {
  requestAnimationFrame(animate)
  if (typeof now !== 'number') now = performance.now()
  // Unlimited (∞) renders on every animation frame; a finite target skips
  // display frames so the rendered rate settles on the requested value.
  if (Number.isFinite(targetFps)) {
    const interval = 1000 / targetFps
    if (now < nextRenderAt - 0.5) return
    nextRenderAt += interval
    if (nextRenderAt < now - interval) nextRenderAt = now + interval
  } else {
    nextRenderAt = now
  }
  if (!fpsWindowStart) fpsWindowStart = now
  fpsWindowFrames++
  // Auto-rotate orbits the camera like a left-drag.  Real elapsed time drives
  // the angle so a capped frame rate does not slow the orbit down; the 0.5 s
  // cap avoids a jump after a backgrounded tab resumes.  While the user is
  // dragging (OrbitControls state not NONE) the automatic orbit pauses.
  if (autoRotate) {
    let orbitDt = 0
    if (autoRotateLastAt !== null) {
      orbitDt = Math.min(0.5, Math.max(0, (now - autoRotateLastAt) / 1000))
    }
    autoRotateLastAt = now
    if (orbitDt > 0 && controls.state === -1) {
      orbitCameraLeft(AUTO_ROTATE_RAD_PER_SEC * orbitDt)
    }
  } else {
    autoRotateLastAt = null
  }
  controls.update()
  renderer.render(scene, camera)
  const elapsed = now - fpsWindowStart
  if (elapsed >= 500) {
    measuredFps = fpsWindowFrames * 1000 / elapsed
    fpsWindowFrames = 0
    fpsWindowStart = now
    updateFpsHud()
  }
}

// ---------- 智能切割：楼层分件 + 天花悬垂装饰 ----------
// The server returns a compact binary (magic L2SC + JSON plan + float32
// positions in block units).  Parts are rendered as separate meshes with
// their own colour so each one can be shown / hidden, and exported as a zip
// of per-part STL / 3MF files plus manifest.json and README.txt.
const CUT_PALETTE = ['#5aa9e6', '#7ed957', '#ffb74d', '#ce93d8', '#ef5350',
  '#4db6ac', '#ffd54f', '#9575cd', '#f06292', '#aed581']
const CUT_DECOR_COLOR = '#ff7ab6'
const cutPanelEl = document.getElementById('cutPanel')
const btnCut = document.getElementById('btnCut')
const btnCloseCut = document.getElementById('btnCloseCut')
const cutSummaryEl = document.getElementById('cutSummary')
const cutWarningsEl = document.getElementById('cutWarnings')
const cutCutListEl = document.getElementById('cutCutList')
const cutPartsListEl = document.getElementById('cutPartsList')
const cutDecorCountEl = document.getElementById('cutDecorCount')
const cutDecorListEl = document.getElementById('cutDecorList')
const cutDecorEnableEl = document.getElementById('cutDecorEnable')
const cutFormatEl = document.getElementById('cutFormat')
const cutSeatBedEl = document.getElementById('cutSeatBed')
const btnCutExport = document.getElementById('btnCutExport')
const cutStatusEl = document.getElementById('cutStatus')

let cutOpen = false
let cutPlan = null
let cutPreviewGroup = null
let cutPartMeshes = new Map()   // part id -> THREE.Mesh
let cutVisibility = new Map()   // part id -> bool
let cutColorById = new Map()    // part id -> css colour
let cutSelectedCuts = null      // Set<number> or null for auto
let cutDecorEnabled = true
let cutBusy = false
let cutReqToken = 0
let cutPreviewTimer = 0

function setCutStatus(text, cls = '') {
  if (!cutStatusEl) return
  cutStatusEl.textContent = text || ''
  cutStatusEl.className = 'status' + (cls ? ' ' + cls : '')
}

function cutForm() {
  const form = new FormData()
  form.append('file', currentFile)
  blockedField(form)
  if (cutSelectedCuts !== null) {
    const list = Array.from(cutSelectedCuts).sort((a, b) => a - b)
    form.append('cuts', JSON.stringify(list))
  }
  form.append('decor', cutDecorEnabled ? '1' : '0')
  return form
}

function cutPartName(plan, part) {
  if (!part) return '-'
  if (part.kind === 'roof') return t('cutKindRoof')
  const num = String(part.label || '').split('_').pop()
  if (part.kind === 'decor') return t('cutKindDecor').replace('{n}', num)
  if (plan && plan.cuts && plan.cuts.length === 0 && plan.floorCount <= 1) return t('cutKindWhole')
  return t('cutKindFloor').replace('{n}', num)
}

function cutPartRef(plan, id) {
  const p = plan && plan.parts ? plan.parts.find(x => x.id === id) : null
  return p ? cutPartName(plan, p) : (id || '-')
}

function formatCutWarning(w, plan) {
  if (!w) return null
  switch (w.code) {
    case 'no_floor_cut':
      return { cls: 'cut-note', text: t('cutWarnNoFloor') }
    case 'many_cuts':
      return { cls: 'cut-warn', text: t('cutWarnManyCuts').replace('{n}', String(w.count)) }
    case 'decor_large':
      return { cls: 'cut-warn', text: t('cutWarnDecorLarge').replace('{n}', String(w.count)).replace('{max}', String(w.maxCells)) }
    case 'many_decor':
      return { cls: 'cut-warn', text: t('cutWarnManyDecor').replace('{n}', String(w.count)) }
    case 'floating_blocks':
      return { cls: 'cut-warn', text: t('cutWarnFloating').replace('{cells}', String(w.cells)).replace('{clusters}', String(w.clusters)) }
    case 'thin_part':
      return { cls: 'cut-warn', text: t('cutWarnThinPart').replace('{part}', cutPartRef(plan, w.part)).replace('{low}', String(w.layers[0])).replace('{high}', String(w.layers[1])) }
    case 'part_floating':
      return { cls: 'cut-warn', text: t('cutWarnPartFloating').replace('{part}', cutPartRef(plan, w.part)).replace('{count}', String(w.count)) }
    case 'empty_part':
      return { cls: 'cut-warn', text: t('cutWarnEmptyPart').replace('{layers}', (w.layers || []).join('–')) }
    default:
      return null
  }
}

function makeCutRow({ checked, color, title, sub, meta, onToggle, partId, cutY }) {
  const row = document.createElement('label')
  row.className = 'cut-row'
  if (partId) row.dataset.partId = partId
  if (cutY !== undefined) row.dataset.cutY = String(cutY)
  const cb = document.createElement('input')
  cb.type = 'checkbox'
  cb.checked = !!checked
  cb.addEventListener('change', () => onToggle(cb.checked))
  row.appendChild(cb)
  if (color) {
    const dot = document.createElement('span')
    dot.className = 'cut-dot'
    dot.style.background = color
    row.appendChild(dot)
  }
  const main = document.createElement('div')
  main.className = 'cut-row-main'
  const trow = document.createElement('div')
  trow.className = 'cut-row-title'
  const name = document.createElement('span')
  name.textContent = title
  trow.appendChild(name)
  if (meta) {
    const tag = document.createElement('span')
    tag.className = 'cut-row-tag'
    tag.textContent = meta
    trow.appendChild(tag)
  }
  const subEl = document.createElement('div')
  subEl.className = 'cut-row-sub'
  subEl.textContent = sub
  main.appendChild(trow)
  main.appendChild(subEl)
  row.appendChild(main)
  return row
}

function renderCutPanel() {
  if (!cutPanelEl) return
  const plan = cutPlan
  if (!plan) {
    cutSummaryEl.textContent = '-'
    cutWarningsEl.innerHTML = ''
    cutCutListEl.innerHTML = ''
    cutPartsListEl.innerHTML = ''
    cutDecorListEl.innerHTML = ''
    cutDecorCountEl.textContent = ''
    return
  }
  const floorParts = plan.parts.filter(p => p.kind !== 'decor')
  const decorParts = plan.parts.filter(p => p.kind === 'decor')

  cutSummaryEl.textContent = t('cutSummary')
    .replace('{blocks}', String(plan.model.blocks))
    .replace('{floors}', String(floorParts.length))
    .replace('{cuts}', String(plan.cuts.length))
    .replace('{decor}', String(decorParts.length))

  cutWarningsEl.innerHTML = ''
  for (const w of (plan.warnings || [])) {
    const info = formatCutWarning(w, plan)
    if (!info) continue
    const el = document.createElement('div')
    el.className = info.cls
    el.textContent = info.text
    cutWarningsEl.appendChild(el)
  }

  // Candidate cut planes (auto-detected) with checkboxes.  Unchecking merges
  // the two bands; the server re-plans with exactly the selected cut list.
  cutCutListEl.innerHTML = ''
  const candidates = Array.isArray(plan.candidates) ? plan.candidates : []
  const rows = candidates.slice()
  if (plan.cuts && plan.cuts.length) {
    for (const c of plan.cuts) {
      if (!rows.some(r => r.y === c.y)) rows.push(c)
    }
  }
  rows.sort((a, b) => a.y - b.y)
  if (!rows.length) {
    const empty = document.createElement('div')
    empty.className = 'cut-empty'
    empty.textContent = t('cutWarnNoFloor')
    cutCutListEl.appendChild(empty)
  } else {
    for (const c of rows) {
      const checked = cutSelectedCuts ? cutSelectedCuts.has(c.y) : true
      cutCutListEl.appendChild(makeCutRow({
        checked,
        title: t('cutCutAt').replace('{y}', String(c.y)).replace('{ny}', String(c.y + 1)),
        sub: t('cutCutMeta')
          .replace('{above}', String(c.plateAbove))
          .replace('{below}', String(c.plateBelow))
          .replace('{score}', Number(c.score || 0).toFixed(2)),
        cutY: c.y,
        onToggle: (on) => {
          if (cutSelectedCuts === null) cutSelectedCuts = new Set(plan.cuts.map(x => x.y))
          if (on) cutSelectedCuts.add(c.y)
          else cutSelectedCuts.delete(c.y)
          scheduleCutPreview(120)
        },
      }))
    }
  }

  // Floor parts with visibility toggles.
  cutPartsListEl.innerHTML = ''
  for (const p of floorParts) {
    cutPartsListEl.appendChild(makeCutRow({
      checked: cutVisibility.get(p.id) !== false,
      color: cutColorById.get(p.id) || '#8a94a6',
      title: cutPartName(plan, p),
      sub: t('cutPartMeta')
        .replace('{low}', String(p.layers[0]))
        .replace('{high}', String(p.layers[1]))
        .replace('{cells}', String(p.cellCount))
        .replace('{size}', `${p.sizeMm[0]}×${p.sizeMm[1]}×${p.sizeMm[2]}`),
      partId: p.id,
      onToggle: (on) => {
        cutVisibility.set(p.id, on)
        applyCutVisibility()
      },
    }))
  }

  // Ceiling-hung decorations.
  cutDecorCountEl.textContent = `(${decorParts.length})`
  if (cutDecorEnableEl) cutDecorEnableEl.checked = cutDecorEnabled
  cutDecorListEl.innerHTML = ''
  if (!decorParts.length) {
    const empty = document.createElement('div')
    empty.className = 'cut-empty'
    empty.textContent = t('cutNoDecor')
    cutDecorListEl.appendChild(empty)
  } else {
    for (const p of decorParts) {
      const a = p.anchor || [0, 0, 0]
      cutDecorListEl.appendChild(makeCutRow({
        checked: cutVisibility.get(p.id) !== false,
        color: CUT_DECOR_COLOR,
        title: cutPartName(plan, p),
        sub: t('cutDecorMeta')
          .replace('{x}', String(a[0]))
          .replace('{y}', String(a[1]))
          .replace('{z}', String(a[2]))
          .replace('{cells}', String(p.cellCount))
          .replace('{host}', cutPartRef(plan, p.attachTo)),
        partId: p.id,
        onToggle: (on) => {
          cutVisibility.set(p.id, on)
          applyCutVisibility()
        },
      }))
    }
  }
}

function applyCutVisibility() {
  for (const [id, mesh] of cutPartMeshes) {
    mesh.visible = cutVisibility.get(id) !== false
  }
}

function disposeCutPreview() {
  if (cutPreviewGroup) {
    scene.remove(cutPreviewGroup)
    cutPreviewGroup.traverse(o => {
      if (o.geometry) o.geometry.dispose()
      if (o.material) o.material.dispose()
    })
    cutPreviewGroup = null
  }
  cutPartMeshes = new Map()
  cutColorById = new Map()
}

function parseCutPreview(buffer) {
  const dv = new DataView(buffer)
  const magic = String.fromCharCode(dv.getUint8(0), dv.getUint8(1), dv.getUint8(2), dv.getUint8(3))
  if (magic !== 'L2SC') throw new Error('bad cut preview')
  const headerLen = dv.getUint32(4, true)
  const header = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, headerLen)))
  const dataOffset = (8 + headerLen + 3) & ~3
  const positions = new Float32Array(buffer, dataOffset, header.triangleCount * 9)
  return { header, positions }
}

function applyCutPreview(buffer) {
  const { header, positions } = parseCutPreview(buffer)
  const plan = header.plan
  cutPlan = plan
  cutSelectedCuts = new Set(plan.cuts.map(c => c.y))
  const nextVis = new Map()
  for (const p of plan.parts) {
    nextVis.set(p.id, cutVisibility.has(p.id) ? cutVisibility.get(p.id) : true)
  }
  cutVisibility = nextVis

  disposeCutPreview()
  cutColorById = new Map()
  const group = new THREE.Group()
  group.name = 'cutPreview'
  let colorIdx = 0
  for (const part of plan.parts) {
    let color
    if (part.kind === 'decor') {
      color = CUT_DECOR_COLOR
    } else {
      color = CUT_PALETTE[colorIdx % CUT_PALETTE.length]
      colorIdx++
    }
    cutColorById.set(part.id, color)
    if (!part.triangleCount) continue
    const start = part.triangleStart * 9
    const arr = positions.subarray(start, start + part.triangleCount * 9)
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(arr, 3))
    geo.computeVertexNormals()
    const mat = new THREE.MeshStandardMaterial({
      color,
      roughness: 0.72,
      metalness: 0.04,
      side: THREE.DoubleSide,
      flatShading: true,
    })
    const mesh = new THREE.Mesh(geo, mat)
    mesh.castShadow = true
    mesh.receiveShadow = true
    mesh.userData.partId = part.id
    mesh.visible = cutVisibility.get(part.id) !== false
    group.add(mesh)
    cutPartMeshes.set(part.id, mesh)
  }

  // Match the placement of the main model so the camera and grid stay valid.
  const frame = currentMesh && currentMesh.userData.blockFrame
  if (frame) {
    group.scale.setScalar(frame.scale)
    group.position.set(-frame.cx * frame.scale, -frame.minY * frame.scale, -frame.cz * frame.scale)
  } else {
    const bb = plan.model.bbox
    const maxDim = Math.max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]) || 1
    const scale = 5 / maxDim
    group.scale.setScalar(scale)
    group.position.set(
      -(bb[0] + bb[3]) / 2 * scale,
      -bb[1] * scale,
      -(bb[2] + bb[5]) / 2 * scale,
    )
  }
  scene.add(group)
  cutPreviewGroup = group
  renderCutPanel()
}

async function cutFetchPreview() {
  if (!cutOpen || !currentFile) return
  const token = ++cutReqToken
  const hadPlan = !!cutPlan
  setCutBusy(true)
  setCutStatus(t('cutPreviewing'))
  setLoading(true)
  try {
    const form = cutForm()
    const resp = await fetch('/api/cut/preview', { method: 'POST', body: form })
    if (!resp.ok) {
      const code = await errorCode(resp)
      throw new Error(exportErrorMessage(code))
    }
    const buf = await resp.arrayBuffer()
    if (token !== cutReqToken) return
    applyCutPreview(buf)
    setCutStatus('')
  } catch (err) {
    if (token !== cutReqToken) return
    const msg = exportErrorMessage(err.message)
    setCutStatus(t('cutPreviewFailed') + msg, 'warn')
    if (!hadPlan) alert(t('cutPreviewFailed') + msg)
  } finally {
    if (token === cutReqToken) {
      setCutBusy(false)
      setLoading(false)
    }
  }
}

function setCutBusy(on) {
  cutBusy = !!on
  if (btnCutExport) btnCutExport.disabled = cutBusy
}

function scheduleCutPreview(delay = 120) {
  if (!cutOpen) return
  if (cutPreviewTimer) {
    clearTimeout(cutPreviewTimer)
    cutPreviewTimer = 0
  }
  if (delay <= 0) {
    cutFetchPreview()
    return
  }
  cutPreviewTimer = setTimeout(() => {
    cutPreviewTimer = 0
    cutFetchPreview()
  }, delay)
}

async function openCutPanel() {
  if (!currentFile) {
    alert(t('errNoModel'))
    return
  }
  if (cutOpen) return
  cutOpen = true
  if (cutPanelEl) cutPanelEl.classList.add('open')
  if (btnCut) {
    btnCut.classList.add('active')
    btnCut.setAttribute('aria-pressed', 'true')
  }
  const settingsPanel = document.getElementById('settingsPanel')
  const btnSettings = document.getElementById('btnSettings')
  if (settingsPanel) settingsPanel.classList.remove('open')
  if (btnSettings) btnSettings.setAttribute('aria-expanded', 'false')

  if (currentMesh) currentMesh.visible = false
  if (sliceRail) sliceRail.classList.remove('visible')

  cutPlan = null
  cutSelectedCuts = null
  cutDecorEnabled = true
  cutVisibility = new Map()
  if (cutDecorEnableEl) cutDecorEnableEl.checked = true
  disposeCutPreview()
  renderCutPanel()
  await cutFetchPreview()
}

function closeCutPanel() {
  if (!cutOpen) return
  cutOpen = false
  cutReqToken++
  if (cutPreviewTimer) {
    clearTimeout(cutPreviewTimer)
    cutPreviewTimer = 0
  }
  if (cutPanelEl) cutPanelEl.classList.remove('open')
  if (btnCut) {
    btnCut.classList.remove('active')
    btnCut.setAttribute('aria-pressed', 'false')
  }
  disposeCutPreview()
  if (currentMesh) currentMesh.visible = true
  if (sliceRail && sliceRange) sliceRail.classList.add('visible')
  setCutBusy(false)
  setLoading(false)
  setCutStatus('')
}

async function exportCutParts() {
  if (!currentFile) {
    alert(t('errNoModel'))
    return
  }
  if (!cutPlan || cutBusy) return
  setCutBusy(true)
  setCutStatus(t('cutExporting'))
  try {
    const form = cutForm()
    form.append('format', (cutFormatEl && cutFormatEl.value) || 'stl')
    if (cutSeatBedEl && !cutSeatBedEl.checked) form.append('seat', '0')
    const resp = await fetch('/api/cut/export', { method: 'POST', body: form })
    if (!resp.ok) {
      const code = await errorCode(resp)
      throw new Error(exportErrorMessage(code))
    }
    const blob = await resp.blob()
    const name = modelStem(currentFile.name) + '_parts.zip'
    triggerDownload(blob, name)
    setCutStatus(`${t('cutExported')} · ${name}`, 'ok')
  } catch (err) {
    const msg = exportErrorMessage(err.message)
    setCutStatus(t('cutExportFailed') + msg, 'warn')
    alert(t('cutExportFailed') + msg)
  } finally {
    setCutBusy(false)
  }
}

function initCutPanel() {
  if (btnCut) {
    btnCut.addEventListener('click', () => {
      if (cutOpen) closeCutPanel()
      else openCutPanel()
    })
  }
  if (btnCloseCut) btnCloseCut.addEventListener('click', () => closeCutPanel())
  if (cutDecorEnableEl) {
    cutDecorEnableEl.addEventListener('change', () => {
      cutDecorEnabled = !!cutDecorEnableEl.checked
      if (cutOpen) scheduleCutPreview(0)
    })
  }
  if (btnCutExport) btnCutExport.addEventListener('click', () => exportCutParts())
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && cutOpen) closeCutPanel()
  })
}

// ---------- 启动 ----------
initSettingsPanel()
initCutPanel()
initBlockedPanel()
initExportModal()
initKeyboardSliders()
initSliceRail()
initAdvExport()
initFpsHud()
initHoverPicker()
setAutoRotate(false)
setLightMode(true)
setMode('plain')
loadMcConfig()
requestAnimationFrame(animate)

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
  get sliceRange() { return sliceRange },
  get sliceBounds() { return [sliceLow, sliceHigh] },
  get sliceLayers() { return sliceLayers },
  get support() { return currentSupport },
  get targetFps() { return targetFps },
  get measuredFps() { return measuredFps },
  get fpsValues() { return FPS_VALUES },
  get activeBoundary() { return activeBoundary },
  get lastActiveSlider() { return lastActiveSlider },
  get autoRotate() { return autoRotate },
  get autoRotateRpm() { return AUTO_ROTATE_RPM },
  get autoRotateRadPerSec() { return AUTO_ROTATE_RAD_PER_SEC },
  get cameraAzimuth() { return controls.getAzimuthalAngle() },
  get meshRotationY() { return currentMesh ? currentMesh.rotation.y : 0 },
  get orbitMode() { return 'spherical-theta' },
  get hoverId() { return hoverCell ? hoverCell.id : null },
  get hoverCell() { return hoverCell ? { ...hoverCell } : null },
  get hoverHighlight() { return hoverHighlightEnabled },
  get blockedBlocks() { return blockedBlocks.slice() },
  get blockedMatched() { return currentBlockedMatched },
  // smart cut state
  get cutOpen() { return cutOpen },
  get cutPlan() { return cutPlan },
  get cutSelectedCuts() { return cutSelectedCuts ? Array.from(cutSelectedCuts).sort((a, b) => a - b) : null },
  get cutDecorEnabled() { return cutDecorEnabled },
  get cutVisibility() { return Object.fromEntries(cutVisibility) },
  get cutPreview() { return cutPreviewGroup },
  get cutPartMeshes() { return cutPartMeshes },
  get cutTriangleCount() { return cutPlan ? cutPlan.parts.reduce((s, p) => s + (p.triangleCount || 0), 0) : 0 },
  openCutPanel,
  closeCutPanel,
  exportCutParts,
  cutFetchPreview,
  setTargetFps,
  setAutoRotate,
  setHoverHighlight(v) {
    hoverHighlightEnabled = !!v
    if (hoverHighlightToggle) hoverHighlightToggle.checked = hoverHighlightEnabled
    updateHoverOutline()
  },
  pickHoverAt,
  applySlice,
  resetSlice,
  settings,
}
