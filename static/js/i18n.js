const LANG_KEY = 'litematica-lang'

const translations = {
  'zh-CN': {
    title: 'STL 文件预览',
    appTitle: 'STL 3D 预览',
    openStl: '打开 STL',
    uploadLitematic: '上传 Litematic',
    downloadStl: '下载 STL',
    resetView: '重置视角',
    clear: '清除',
    fileName: '文件名:',
    triangles: '三角面:',
    vertices: '顶点:',
    size: '尺寸:',
    volume: '体积:',
    placeholder: '拖入或点击上方按钮打开 STL 文件',
    colorLabel: '显示颜色:',
    swatchRed: '默认红',
    swatchCyan: '天蓝',
    swatchGreen: '草绿',
    swatchOrange: '橙',
    swatchPurple: '紫',
    swatchRed2: '红',
    swatchGray: '灰',
    swatchWhite: '白',
    dragHint: '拖拽旋转 / 滚轮缩放',
    themeDark: '☾ 深色',
    themeLight: '☀ 浅色',
    lightPoint: '◐ 点光',
    lightAmbient: '● 环境光',
    unknown: '未命名',
    errLitematic: 'Litematic 转换失败:\n',
    errNoModel: '请先加载一个模型',
    errStlParse: 'STL 文件解析失败:\n',
    errDropStl: '请拖入 .stl 文件',
    langSwitch: 'EN',
    settings: '渲染设置',
    renderMode: '显示模式',
    modePlain: '纯色',
    modeColor: '方块色',
    modeTexture: 'MC 贴图',
    modePlainHint: '整个模型使用同一颜色',
    modeColorHint: '每种方块使用一种颜色',
    modeTextureHint: '使用 Minecraft 原版贴图',
    material: '材质',
    roughness: '粗糙度',
    metalness: '金属度',
    exposure: '曝光',
    ambient: '环境光',
    keyLight: '主光',
    fillLight: '补光',
    rimLight: '轮廓光',
    shadows: '阴影',
    showGrid: '显示网格',
    showGround: '显示地面',
    wireframe: '线框叠加',
    bgColor: '背景色',
    resetSettings: '恢复默认',
    mcSettings: 'Minecraft 资源',
    mcPath: '游戏目录 / jar 路径',
    mcPathPlaceholder: '例如 D:\\minecraft\\.minecraft',
    resourcePack: '材质包',
    noResourcePack: '仅原版 (jar)',
    textureSize: '贴图分辨率',
    texture16: '16 x 16',
    texture32: '32 x 32',
    texture64: '64 x 64',
    textureOriginal: '原始尺寸',
    save: '保存',
    saved: '已保存',
    mcNotSet: '未设置 Minecraft 路径',
    mcReady: '已就绪',
    download3mf: '下载 3MF',
    colorMap: '方块颜色映射',
    colorMapHint: '点击方块名可自定义颜色',
    resetColors: '重置颜色',
    apply: '应用',
    cancel: '取消',
    blockCount: '方块数',
    materialCount: '材质数',
    textureCount: '贴图数',
    loading: '加载中...',
    noTextures: '未找到贴图',
    exportSettings: '导出',
    unitSize: '每方块尺寸 (mm)',
    unitHint: '同时用于 STL 与 3MF 导出。Minecraft 一个方块通常按 10mm 打印。',
    exportRatio: '导出比例',
    ratioHint: '1 方块 = {mm} mm，缩放 1:{scale}',
    printSize: '打印尺寸',
    applyScale: '应用并重新导出',
    scaleApplied: '已应用',
    supportTitle: '支撑检查',
    supportCheck: '高亮疑似浮空 / 悬垂',
    supportHint: '半透明高亮可透视模型；红色=浮空，橙色=悬垂',
    supportInfo: '支撑:',
    supportFloating: '浮空',
    supportOverhang: '悬垂',
    supportNone: '无',
    scene: '场景',
    lights: '灯光',
  },
  en: {
    title: 'STL File Viewer',
    appTitle: 'STL 3D Viewer',
    openStl: 'Open STL',
    uploadLitematic: 'Upload Litematic',
    downloadStl: 'Download STL',
    resetView: 'Reset View',
    clear: 'Clear',
    fileName: 'File:',
    triangles: 'Triangles:',
    vertices: 'Vertices:',
    size: 'Size:',
    volume: 'Volume:',
    placeholder: 'Drag & drop or click to open STL file',
    colorLabel: 'Color:',
    swatchRed: 'Default Red',
    swatchCyan: 'Cyan',
    swatchGreen: 'Green',
    swatchOrange: 'Orange',
    swatchPurple: 'Purple',
    swatchRed2: 'Red',
    swatchGray: 'Gray',
    swatchWhite: 'White',
    dragHint: 'Drag to rotate / Scroll to zoom',
    themeDark: '☾ Dark',
    themeLight: '☀ Light',
    lightPoint: '◐ Point Light',
    lightAmbient: '● Ambient Light',
    unknown: 'Unnamed',
    errLitematic: 'Litematic conversion failed:\n',
    errNoModel: 'Please load a model first',
    errStlParse: 'STL file parse failed:\n',
    errDropStl: 'Please drop a .stl file',
    langSwitch: '中',
    settings: 'Render settings',
    renderMode: 'Display mode',
    modePlain: 'Solid',
    modeColor: 'Block colour',
    modeTexture: 'MC texture',
    modePlainHint: 'One colour for the whole model',
    modeColorHint: 'One colour per block type',
    modeTextureHint: 'Original Minecraft textures',
    material: 'Material',
    roughness: 'Roughness',
    metalness: 'Metalness',
    exposure: 'Exposure',
    ambient: 'Ambient',
    keyLight: 'Key light',
    fillLight: 'Fill light',
    rimLight: 'Rim light',
    shadows: 'Shadows',
    showGrid: 'Show grid',
    showGround: 'Show ground',
    wireframe: 'Wireframe overlay',
    bgColor: 'Background',
    resetSettings: 'Reset to defaults',
    mcSettings: 'Minecraft resources',
    mcPath: 'Game folder / jar path',
    mcPathPlaceholder: 'e.g. D:\\minecraft\\.minecraft',
    resourcePack: 'Resource pack',
    noResourcePack: 'Vanilla only (jar)',
    textureSize: 'Texture resolution',
    texture16: '16 x 16',
    texture32: '32 x 32',
    texture64: '64 x 64',
    textureOriginal: 'Original size',
    save: 'Save',
    saved: 'Saved',
    mcNotSet: 'Minecraft path not set',
    mcReady: 'Ready',
    download3mf: 'Download 3MF',
    colorMap: 'Block colour map',
    colorMapHint: 'Click a block name to customise its colour',
    resetColors: 'Reset colours',
    apply: 'Apply',
    cancel: 'Cancel',
    blockCount: 'Blocks',
    materialCount: 'Materials',
    textureCount: 'Textures',
    loading: 'Loading...',
    noTextures: 'No textures found',
    exportSettings: 'Export',
    unitSize: 'Size per block (mm)',
    unitHint: 'Used for both the STL and the 3MF export. A Minecraft block is usually printed at 10mm.',
    exportRatio: 'Export scale',
    ratioHint: '1 block = {mm} mm, scale 1:{scale}',
    printSize: 'Print size',
    applyScale: 'Apply and re-export',
    scaleApplied: 'Applied',
    supportTitle: 'Support check',
    supportCheck: 'Highlight floating / overhanging',
    supportHint: 'Translucent highlight sees through the model; red = floating, orange = overhang',
    supportInfo: 'Support:',
    supportFloating: 'floating',
    supportOverhang: 'overhang',
    supportNone: 'none',
    scene: 'Scene',
    lights: 'Lights',
  },
}

let currentLang = 'zh-CN'

export function getLang() {
  return currentLang
}

export function t(key) {
  return translations[currentLang]?.[key] ?? translations['zh-CN']?.[key] ?? key
}

export function setLang(lang) {
  if (lang !== 'zh-CN' && lang !== 'en') return
  currentLang = lang
  localStorage.setItem(LANG_KEY, lang)
  document.documentElement.lang = lang
  applyTranslations()
}

export function initI18n() {
  const saved = localStorage.getItem(LANG_KEY)
  const browser = navigator.language?.startsWith('zh') ? 'zh-CN' : 'en'
  currentLang = (saved === 'en' || saved === 'zh-CN') ? saved : browser
  document.documentElement.lang = currentLang
  applyTranslations()
  return currentLang
}

export function switchLang() {
  const newLang = currentLang === 'zh-CN' ? 'en' : 'zh-CN'
  setLang(newLang)
  return newLang
}

function applyTranslations() {
  document.querySelectorAll('[data-i18n]').forEach(el => {
    el.textContent = t(el.dataset.i18n)
  })
  document.querySelectorAll('[data-i18n-title]').forEach(el => {
    el.title = t(el.dataset.i18nTitle)
  })
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
    el.placeholder = t(el.dataset.i18nPlaceholder)
  })
}
