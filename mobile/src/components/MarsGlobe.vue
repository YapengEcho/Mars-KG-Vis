<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import realTextureUrl from '../assets/mars.webp'
import { CtxSurface, type CtxState } from '../lib/ctxSurface'
import {
  catalogCellDistance,
  groundScale,
  maxGlobeDistance,
  scaleAt,
  scaleDistance,
  type GlobeScale,
  type GlobeSnapshot,
} from '../lib/globeScales'
import { catalogCellBounds, catalogCellSize } from '../lib/catalogGrid'
import {
  CTX_START_DISTANCE,
  GLOBE_FOV,
  GLOBE_RADIUS,
  globeView,
  dragSpeed,
  nativeZoomDistance,
  tilesInView,
} from '../lib/ctxTiles'
import {
  cartesianToLonLat,
  formatMarsCoordinate,
  isMarsCoordinate,
  lonLatToCartesian,
  normalizeLongitude,
  type MarsCoordinate,
} from '../lib/marsCoordinates'
import { typeInfo, type SlideType } from '../types'

interface GlobePoint {
  id: string
  longitude: number
  latitude: number
  type: string
  name: string
}

const props = withDefaults(
  defineProps<{
    points: GlobePoint[]
    selectedId?: string
    showCtx?: boolean
    showPoints?: boolean
  }>(),
  { showCtx: true, showPoints: true },
)
const emit = defineEmits<{
  select: [id: string]
  basemap: [state: 'loading' | 'ready' | 'fallback']
  imagery: [state: CtxState, displayedLevel: number | null]
  scale: [scale: GlobeScale]
}>()
const host = ref<HTMLDivElement | null>(null)
const failed = ref(false)
const ready = ref(false)
const centerText = ref('')
const pinned = ref<MarsCoordinate>()
function positionText(point: MarsCoordinate) {
  const lon = normalizeLongitude(point.longitude)
  return (
    Math.abs(lon).toFixed(4) +
    '°' +
    (lon < 0 ? 'W' : 'E') +
    ' · ' +
    Math.abs(point.latitude).toFixed(4) +
    '°' +
    (point.latitude < 0 ? 'S' : 'N')
  )
}
function returnToPin() {
  if (pinned.value) flyTo(pinned.value.longitude, pinned.value.latitude)
}
const scaleBar = ref<ReturnType<typeof groundScale>>()
const usablePoints = computed(() => props.points.filter(isMarsCoordinate))
const selected = computed(() => usablePoints.value.find((point) => point.id === props.selectedId))
const radius = GLOBE_RADIUS
const overviewPosition = new THREE.Vector3(0, 0.65, 6.7)
const overviewAltitude = overviewPosition.length() - radius

function colorForType(type: string): string {
  return type in typeInfo ? typeInfo[type as SlideType].color : '#e5bd8e'
}

let renderer: THREE.WebGLRenderer | undefined
let scene: THREE.Scene | undefined
let camera: THREE.PerspectiveCamera | undefined
let renderCamera: THREE.PerspectiveCamera | undefined
let ctxLayer: CtxSurface | undefined
let viewWidth = 0
let viewHeight = 0
let nextTileCheck = 0
let lastScale: GlobeScale = 'global'
let zoomTransition: { from: number; to: number; start: number } | undefined
let lastTileDistance = -1
const lastTileDirection = new THREE.Vector3()
const viewDirection = new THREE.Vector3()
let controls: OrbitControls | undefined
let markers: THREE.InstancedMesh | undefined
let markerDirections: THREE.Vector3[] = []
let markerScale = 1
let selectedRing: THREE.Mesh | undefined
let selectionDot: THREE.Mesh | undefined
let resizeObserver: ResizeObserver | undefined
let intersectionObserver: IntersectionObserver | undefined
let motionPreference: MediaQueryList | undefined
let frame = 0
let needsDraw = true
const drawnPosition = new THREE.Vector3()
function invalidate() {
  needsDraw = true
}
let inView = true
let reducedMotion = false
let pointerStart: { x: number; y: number } | undefined
let focusAnimation: { start: THREE.Vector3; turn: THREE.Quaternion; began: number } | undefined
const focusRotation = new THREE.Quaternion()
const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
const trackedTextures: THREE.Texture[] = []
let surfaceMaterial: THREE.MeshStandardMaterial | undefined
const legacyTextureUrl = `${import.meta.env.BASE_URL}textures/mars.jpg`

// An original procedural illustration, without geographic imagery or elevation claims.
function makeIllustrativeTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 768
  canvas.height = 384
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas is unavailable')
  let seed = 0x47a329
  const random = (): number => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
  const field = new Float32Array(32 * 32 * 32)
  for (let index = 0; index < field.length; index++) field[index] = random()
  const lattice = (x: number, y: number, z: number): number =>
    field[(x & 31) + ((y & 31) << 5) + ((z & 31) << 10)]!
  const blend = (start: number, end: number, amount: number): number =>
    start + (end - start) * amount
  const fade = (value: number): number => value * value * (3 - 2 * value)
  const noise = (x: number, y: number, z: number): number => {
    const ix = Math.floor(x),
      iy = Math.floor(y),
      iz = Math.floor(z)
    const fx = fade(x - ix),
      fy = fade(y - iy),
      fz = fade(z - iz)
    return blend(
      blend(
        blend(lattice(ix, iy, iz), lattice(ix + 1, iy, iz), fx),
        blend(lattice(ix, iy + 1, iz), lattice(ix + 1, iy + 1, iz), fx),
        fy,
      ),
      blend(
        blend(lattice(ix, iy, iz + 1), lattice(ix + 1, iy, iz + 1), fx),
        blend(lattice(ix, iy + 1, iz + 1), lattice(ix + 1, iy + 1, iz + 1), fx),
        fy,
      ),
      fz,
    )
  }
  const pixels = context.createImageData(canvas.width, canvas.height)
  for (let y = 0; y < canvas.height; y++) {
    const latitude = (0.5 - y / canvas.height) * Math.PI
    const cosLat = Math.cos(latitude)
    const ny = Math.sin(latitude)
    for (let x = 0; x < canvas.width; x++) {
      // SphereGeometry maps its u=0.25 line onto longitude zero.
      const longitude = (x / canvas.width) * Math.PI * 2 - Math.PI / 2
      const nx = Math.sin(longitude) * cosLat
      const nz = Math.cos(longitude) * cosLat
      // Sample noise in three dimensions so the longitude seam remains continuous.
      const continental = noise(nx * 2.7 + 13.2, ny * 2.7 + 7.8, nz * 2.7 + 17.3)
      const regional = noise(nx * 6.8 + continental * 1.8 + 5.1, ny * 6.8 + 11.7, nz * 6.8 + 2.4)
      const detail = noise(nx * 19.3 + 7.2, ny * 19.3 + 21.1, nz * 19.3 + 9.5)
      const grain = noise(nx * 71.7 + 4.3, ny * 71.7 + 2.7, nz * 71.7 + 1.6)
      const region = continental * 0.73 + regional * 0.27
      const dark = fade(Math.max(0, Math.min(1, (region - 0.43) / 0.29))) * 0.82
      const shade = (regional - 0.5) * 19 + (detail - 0.5) * 14 + (grain - 0.5) * 5
      const polar = Math.max(0, (Math.abs(ny) - 0.988 - (regional - 0.5) * 0.006) * 65)
      const cap = Math.min(0.68, polar)
      const index = (y * canvas.width + x) * 4
      pixels.data[index] = (blend(186, 104, dark) + shade) * (1 - cap) + 221 * cap
      pixels.data[index + 1] = (blend(115, 74, dark) + shade * 0.82) * (1 - cap) + 207 * cap
      pixels.data[index + 2] = (blend(78, 56, dark) + shade * 0.66) * (1 - cap) + 185 * cap
      pixels.data[index + 3] = 255
    }
  }
  context.putImageData(pixels, 0, 0)
  // A few shallow, illustrative crater rims; these are not mapped features.
  const craters = [
    { lon: -29, lat: 24, size: 6.5 },
    { lon: 35, lat: -13, size: 8.2 },
    { lon: 74, lat: 37, size: 4.7 },
    { lon: -56, lat: -33, size: 4.2 },
  ]
  for (let index = 0; index < 20; index++)
    craters.push({
      lon: random() * 360 - 180,
      lat: random() * 124 - 62,
      size: 1.3 + random() * 3.8,
    })
  for (const crater of craters) {
    const latitude = (crater.lat * Math.PI) / 180
    const centerX = (((crater.lon + 90 + 360) % 360) / 360) * canvas.width
    const centerY = ((90 - crater.lat) / 180) * canvas.height
    const verticalRadius = (crater.size / 180) * canvas.height
    const horizontalRadius = verticalRadius / Math.cos(latitude)
    for (const offset of [-canvas.width, 0, canvas.width]) {
      context.save()
      context.translate(centerX + offset, centerY)
      context.scale(horizontalRadius, verticalRadius)
      const basin = context.createRadialGradient(-0.1, -0.12, 0.03, 0, 0, 1)
      basin.addColorStop(0, 'rgba(58, 35, 23, 0.07)')
      basin.addColorStop(0.63, 'rgba(58, 35, 23, 0.12)')
      basin.addColorStop(0.79, 'rgba(47, 29, 20, 0.21)')
      basin.addColorStop(0.89, 'rgba(232, 177, 123, 0.18)')
      basin.addColorStop(1, 'rgba(186, 115, 78, 0)')
      context.fillStyle = basin
      context.beginPath()
      context.arc(0, 0, 1, 0, Math.PI * 2)
      context.fill()
      context.restore()
    }
  }
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.wrapS = THREE.RepeatWrapping
  trackedTextures.push(texture)
  return texture
}

function addGlobe(): void {
  if (!scene) return
  const surfaceTexture = makeIllustrativeTexture()
  surfaceMaterial = new THREE.MeshStandardMaterial({
    map: surfaceTexture,
    bumpMap: surfaceTexture,
    bumpScale: 0.024,
    roughness: 1,
    metalness: 0,
  })
  const surface = new THREE.Mesh(new THREE.SphereGeometry(radius, 80, 48), surfaceMaterial)
  scene.add(surface)
  loadRealTexture()
  const atmosphere = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 1.028, 64, 40),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.BackSide,
      uniforms: { glowColor: { value: new THREE.Color('#d39268') } },
      vertexShader: `varying vec3 vNormal; varying vec3 vView;
        void main() {
          vec4 viewPosition = modelViewMatrix * vec4(position, 1.0);
          vNormal = normalize(normalMatrix * normal);
          vView = normalize(-viewPosition.xyz);
          gl_Position = projectionMatrix * viewPosition;
        }`,
      fragmentShader: `uniform vec3 glowColor; varying vec3 vNormal; varying vec3 vView;
        void main() {
          float rim = pow(1.0 - abs(dot(normalize(vNormal), normalize(vView))), 3.4);
          gl_FragColor = vec4(glowColor, rim * 0.13);
        }`,
    }),
  )
  scene.add(atmosphere)
  const keyLight = new THREE.DirectionalLight('#fff0df', 2.7)
  keyLight.position.set(-5, 3, 4)
  scene.add(keyLight)
  scene.add(new THREE.AmbientLight('#ddd0c4', 0.28))
  const fill = new THREE.DirectionalLight('#94a3ad', 0.1)
  fill.position.set(4, -1, -2)
  scene.add(fill)
  selectedRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.066, 0.007, 8, 40),
    new THREE.MeshBasicMaterial({ color: '#fff0ca' }),
  )
  selectionDot = new THREE.Mesh(
    new THREE.SphereGeometry(0.028, 12, 8),
    new THREE.MeshBasicMaterial({ color: '#fff3cf' }),
  )
  selectedRing.visible = selectionDot.visible = false
  scene.add(selectedRing, selectionDot)
}

// Swap in a sourced equirectangular base map once it loads; the procedural
// canvas texture stays as the fallback so the globe still renders offline.
// Base map: Solar System Scope "2k_mars.jpg" (CC BY 4.0), 2048 x 1024.
function loadRealTexture(): void {
  const loader = new THREE.TextureLoader()
  function showTexture(texture: THREE.Texture): void {
    if (!surfaceMaterial || failed.value) {
      texture.dispose()
      return
    }
    texture.colorSpace = THREE.SRGBColorSpace
    texture.wrapS = THREE.RepeatWrapping
    // SphereGeometry's u=0.25 line faces longitude zero; shift the standard
    // equirectangular map (u=0 at 180°W) so east-positive longitudes align.
    texture.offset.x = 0.25
    texture.anisotropy = Math.min(8, renderer?.capabilities.getMaxAnisotropy() ?? 1)
    trackedTextures.push(texture)
    surfaceMaterial.map = texture
    surfaceMaterial.bumpMap = null
    surfaceMaterial.needsUpdate = true
    invalidate()
    emit('basemap', 'ready')
  }
  loader.load(realTextureUrl, showTexture, undefined, () => {
    if (!surfaceMaterial || failed.value) return
    loader.load(legacyTextureUrl, showTexture, undefined, () => {
      if (surfaceMaterial && !failed.value) emit('basemap', 'fallback')
    })
  })
}

function disposeMesh(mesh: THREE.Mesh): void {
  mesh.geometry.dispose()
  const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
  materials.forEach((material) => material.dispose())
}

function rebuildMarkers(): void {
  invalidate()
  if (!scene) return
  if (markers) {
    scene.remove(markers)
    disposeMesh(markers)
    markers.dispose()
    markers = undefined
  }
  const points = usablePoints.value
  markerDirections = points.map(
    (point) => new THREE.Vector3(...lonLatToCartesian(point.longitude, point.latitude)),
  )
  if (points.length) {
    markers = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.018, 8, 6),
      new THREE.MeshBasicMaterial({ color: '#ffffff' }),
      points.length,
    )
    points.forEach((point, index) => {
      markers!.setColorAt(index, new THREE.Color(colorForType(point.type)))
    })
    placeMarkers(markerScale)
    markers.visible = props.showPoints
    if (markers.instanceColor) markers.instanceColor.needsUpdate = true
    scene.add(markers)
  }
  updateSelection(false)
}

function placeMarkers(scale: number): void {
  markerScale = scale
  if (!markers) return
  const matrix = new THREE.Matrix4().makeScale(scale, scale, scale)
  const height = radius + 0.001 + 0.018 * scale
  markerDirections.forEach((normal, index) => {
    matrix.setPosition(normal.x * height, normal.y * height, normal.z * height)
    markers!.setMatrixAt(index, matrix)
  })
  markers.instanceMatrix.needsUpdate = true
  markers.computeBoundingSphere()
}

function warmScale(scale: GlobeScale, point?: MarsCoordinate) {
  // A tap during a flight should reuse the destination, not fetch its midpoint.
  if (!point && focusAnimation) return
  const target = point ?? getView()
  if (
    !camera ||
    !props.showCtx ||
    !target ||
    camera.position.length() <= CTX_START_DISTANCE ||
    scale === 'global'
  )
    return
  const distance = scaleDistance(scale, viewHeight, overviewPosition.length())
  ctxLayer?.warm(tilesInView(target, distance, viewWidth, viewHeight))
}

function flyTo(longitude: number, latitude: number, warm = true): void {
  if (!camera) return
  zoomTransition = undefined
  const direction = new THREE.Vector3(
    ...lonLatToCartesian(longitude, THREE.MathUtils.clamp(latitude, -89.9999, 89.9999)),
  )
  const distance = camera.position.length()
  const tiles = props.showCtx
    ? tilesInView({ longitude, latitude }, distance, viewWidth, viewHeight)
    : []
  const cached = ctxLayer?.hasAll(tiles)
  if (tiles.length) ctxLayer?.update(true, tiles)
  else if (warm) warmScale('detail', { longitude, latitude })
  lastTileDistance = -1
  nextTileCheck = 0
  if (reducedMotion || cached) {
    camera.position.copy(direction.multiplyScalar(camera.position.length()))
    controls?.update()
    focusAnimation = undefined
  } else {
    const turn = new THREE.Quaternion().setFromUnitVectors(
      camera.position.clone().normalize(),
      direction,
    )
    focusAnimation = { start: camera.position.clone(), turn, began: performance.now() }
  }
}

function focusPoint(id: string, warm = true): void {
  const point = usablePoints.value.find((item) => item.id === id)
  if (!point) return
  flyTo(point.longitude, point.latitude, warm)
}

/** Rotate the globe so the given coordinate faces the camera. */
function focusCoordinate(longitude: number, latitude: number): void {
  pinned.value = { longitude, latitude }
  flyTo(longitude, latitude)
}

function updateSelection(shouldFocus = true): void {
  invalidate()
  if (!selectedRing || !selectionDot) return
  const point = selected.value
  selectedRing.visible = selectionDot.visible = props.showPoints && Boolean(point)
  if (!point) return
  const position = new THREE.Vector3(
    ...lonLatToCartesian(point.longitude, point.latitude, radius + 0.001 + 0.035 * markerScale),
  )
  selectedRing.scale.setScalar(markerScale)
  selectionDot.scale.setScalar(markerScale)
  selectedRing.position.copy(position)
  selectedRing.quaternion.setFromUnitVectors(
    new THREE.Vector3(0, 0, 1),
    position.clone().normalize(),
  )
  selectionDot.position.copy(position)
  if (shouldFocus) focusPoint(point.id)
}

function zoom(factor: number): void {
  if (!camera || !controls) return
  zoomTransition = undefined
  focusAnimation = undefined
  camera.position.setLength(
    THREE.MathUtils.clamp(
      camera.position.length() * factor,
      controls.minDistance,
      controls.maxDistance,
    ),
  )
  controls.update()
}

function zoomIn(): void {
  zoom(camera && camera.position.length() <= CTX_START_DISTANCE ? 0.6 : 0.84)
}
function zoomOut(): void {
  zoom(camera && camera.position.length() < CTX_START_DISTANCE ? 1 / 0.6 : 1 / 0.84)
}
function selectScale(scale: GlobeScale): void {
  if (!camera || !controls || failed.value) return
  if (focusAnimation) {
    camera.position.copy(focusAnimation.start).applyQuaternion(focusAnimation.turn)
    focusAnimation = undefined
  }
  const to = scaleDistance(scale, viewHeight, overviewPosition.length())
  const destination = getView()
  const tiles =
    destination && props.showCtx ? tilesInView(destination, to, viewWidth, viewHeight) : []
  const cached = ctxLayer?.hasAll(tiles)
  // Start the destination download on tap, skipping transient levels during the flight.
  if (tiles.length) ctxLayer?.update(true, tiles)
  lastTileDistance = -1
  nextTileCheck = 0
  zoomTransition = undefined
  if (reducedMotion || cached) camera.position.setLength(to)
  else zoomTransition = { from: camera.position.length(), to, start: performance.now() }
  controls.update()
}

function getView(): GlobeSnapshot | null {
  if (!camera || failed.value) return null
  const { x, y, z } = camera.position
  return { ...cartesianToLonLat(x, y, z), distance: camera.position.length() }
}

function restoreView(view: GlobeSnapshot): void {
  if (!camera || !controls || failed.value) return
  cancelFlight()
  const distance = THREE.MathUtils.clamp(view.distance, controls.minDistance, controls.maxDistance)
  const latitude = THREE.MathUtils.clamp(view.latitude, -89.9999, 89.9999)
  camera.position.set(...lonLatToCartesian(view.longitude, latitude, distance))
  controls.update()
}

function focusCell(index: number): void {
  const { west, south, east, north } = catalogCellBounds(index)
  restoreView({
    longitude: (west + east) / 2,
    latitude: (south + north) / 2,
    distance: catalogCellDistance(viewWidth, viewHeight, catalogCellSize),
  })
}
function retryImagery(): void {
  ctxLayer?.retry()
}
function resetView(): void {
  ctxLayer?.cancelWarm()
  pinned.value = undefined
  if (!camera) return
  zoomTransition = undefined
  focusAnimation = undefined
  camera.position.copy(overviewPosition)
  controls?.target.set(0, 0, 0)
  controls?.update()
}

const supportsImagery = computed(() => ready.value && !failed.value)
defineExpose({
  zoomIn,
  zoomOut,
  resetView,
  focusPoint,
  focusCoordinate,
  warmScale,
  selectScale,
  getView,
  restoreView,
  focusCell,
  retryImagery,
  supportsImagery,
})

function onKeydown(event: KeyboardEvent): void {
  if (!camera) return
  if (event.key === '+' || event.key === '=') zoomIn()
  else if (event.key === '-') zoomOut()
  else if (event.key === 'Home') resetView()
  else if (event.key.startsWith('Arrow')) {
    focusAnimation = undefined
    zoomTransition = undefined
    const spherical = new THREE.Spherical().setFromVector3(camera.position)
    const step = 0.2 * dragSpeed(spherical.radius)
    if (event.key === 'ArrowLeft') spherical.theta -= step
    else if (event.key === 'ArrowRight') spherical.theta += step
    else if (event.key === 'ArrowUp') spherical.phi -= step
    else if (event.key === 'ArrowDown') spherical.phi += step
    spherical.makeSafe()
    camera.position.setFromSpherical(spherical)
    controls?.update()
  } else return
  event.preventDefault()
}

function onPointerDown(event: PointerEvent): void {
  // A second finger cancels the pending tap, including when it lifts first.
  pointerStart = event.isPrimary ? { x: event.clientX, y: event.clientY } : undefined
  focusAnimation = undefined
}

function cancelFlight(): void {
  ctxLayer?.cancelWarm()
  zoomTransition = undefined
  focusAnimation = undefined
}

function cancelTap(): void {
  pointerStart = undefined
}

function onPointerUp(event: PointerEvent): void {
  if (!pointerStart || !renderer || !renderCamera || !markers?.visible) return
  const distance = Math.hypot(event.clientX - pointerStart.x, event.clientY - pointerStart.y)
  pointerStart = undefined
  if (distance > (camera && camera.position.length() <= CTX_START_DISTANCE ? 3 : 7)) return
  const rectangle = renderer.domElement.getBoundingClientRect()
  pointer.set(
    ((event.clientX - rectangle.left) / rectangle.width) * 2 - 1,
    (-(event.clientY - rectangle.top) / rectangle.height) * 2 + 1,
  )
  raycaster.setFromCamera(pointer, renderCamera)
  const intersection = raycaster.intersectObject(markers)[0]
  if (!intersection || intersection.instanceId === undefined) return
  const point = usablePoints.value[intersection.instanceId]
  if (!point) return
  // Raycast the surface too: markers on the hidden hemisphere must not be clickable.
  const markerPosition = new THREE.Vector3(...lonLatToCartesian(point.longitude, point.latitude))
  if (
    markerPosition.dot(renderCamera.position.clone().normalize()) <
    radius / renderCamera.position.length()
  )
    return
  emit('select', point.id)
}

function resize(): void {
  invalidate()
  if (!host.value || !renderer || !camera || !renderCamera || !controls) return
  const width = host.value.clientWidth
  const height = host.value.clientHeight
  if (!width || !height) return
  viewWidth = width
  viewHeight = height
  lastTileDistance = -1
  controls.minDistance = nativeZoomDistance(height)
  camera.aspect = width / height
  renderCamera.aspect = camera.aspect
  renderCamera.updateProjectionMatrix()
  camera.updateProjectionMatrix()
  renderer.setSize(width, height, false)
}

function updateGlobeView(now: number): void {
  if (!camera || !renderCamera || !controls) return
  const distance = camera.position.length()
  if (viewHeight > 0) {
    const scale = groundScale(distance, viewHeight)
    if (scale.label !== scaleBar.value?.label || scale.width !== scaleBar.value?.width)
      scaleBar.value = scale
  }
  const currentScale = scaleAt(distance, viewHeight)
  if (currentScale !== lastScale) {
    lastScale = currentScale
    emit('scale', currentScale)
  }
  const view = globeView(distance)
  renderCamera.position.copy(camera.position).setLength(view.distance)
  renderCamera.quaternion.copy(camera.quaternion)
  if (Math.abs(renderCamera.fov - view.fov) > 1e-8) {
    renderCamera.fov = view.fov
    renderCamera.updateProjectionMatrix()
  }
  controls.rotateSpeed = dragSpeed(distance)
  controls.enableDamping = !reducedMotion && distance > CTX_START_DISTANCE
  const center = cartesianToLonLat(camera.position.x, camera.position.y, camera.position.z)
  centerText.value = positionText(center)
  // Keep the selected point legible without covering the landslide beneath it.
  const targetMarkerScale = Math.min(1, (view.scale * (view.distance - radius)) / overviewAltitude)
  if (Math.abs(targetMarkerScale - markerScale) > markerScale * 0.025) {
    placeMarkers(targetMarkerScale)
    updateSelection(false)
  }
  if (focusAnimation || zoomTransition || now < nextTileCheck) return
  nextTileCheck = now + 45
  viewDirection.copy(camera.position).normalize()
  if (
    Math.abs(distance - lastTileDistance) < distance * 0.00001 &&
    viewDirection.distanceToSquared(lastTileDirection) < (view.scale * 0.00001) ** 2
  )
    return
  lastTileDistance = distance
  lastTileDirection.copy(viewDirection)
  ctxLayer?.update(
    props.showCtx && distance <= CTX_START_DISTANCE,
    props.showCtx ? tilesInView(center, distance, viewWidth, viewHeight) : [],
  )
}

function animate(now: number): void {
  frame = 0
  if (!renderer || !scene || !camera || !renderCamera || !inView || document.hidden || failed.value)
    return
  if (focusAnimation) {
    const progress = Math.min(1, (now - focusAnimation.began) / 550)
    const eased = 1 - Math.pow(1 - progress, 3)
    focusRotation.identity().slerp(focusAnimation.turn, eased)
    camera.position.copy(focusAnimation.start).applyQuaternion(focusRotation)
    if (progress === 1) focusAnimation = undefined
  }
  if (zoomTransition) {
    const { from, to, start } = zoomTransition
    const t = Math.min(1, (now - start) / 240)
    const eased = t * t * (3 - 2 * t)
    camera.position.setLength(from * (to / from) ** eased)
    if (t === 1) zoomTransition = undefined
  }
  controls?.update()
  updateGlobeView(now)
  // OrbitControls can update outside this frame. Compare against the last
  // rendered pose so a stationary globe does not queue identical GPU work.
  if (needsDraw || drawnPosition.distanceToSquared(camera.position) > 1e-24) {
    renderer.render(scene, renderCamera)
    drawnPosition.copy(camera.position)
    needsDraw = false
  }
  ready.value = true
  frame = requestAnimationFrame(animate)
}

function resume(): void {
  invalidate()
  if (!frame && !document.hidden && inView && !failed.value) frame = requestAnimationFrame(animate)
}

function onVisibilityChange(): void {
  ctxLayer?.setPaused(document.hidden || !inView)
  if (document.hidden && frame) {
    cancelAnimationFrame(frame)
    frame = 0
  } else resume()
}

function updateMotionPreference(): void {
  reducedMotion = motionPreference?.matches ?? false
  if (controls) controls.enableDamping = !reducedMotion
  if (reducedMotion && zoomTransition && camera) {
    camera.position.setLength(zoomTransition.to)
    zoomTransition = undefined
  }
  if (reducedMotion && focusAnimation && camera) {
    camera.position.copy(focusAnimation.start).applyQuaternion(focusAnimation.turn)
    focusAnimation = undefined
  }
}

function onContextLost(event: Event): void {
  event.preventDefault()
  failed.value = true
  ctxLayer?.dispose()
  emit('imagery', 'off', null)
  emit('basemap', 'fallback')
  if (frame) cancelAnimationFrame(frame)
  frame = 0
}

onMounted(() => {
  if (!host.value) return
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: true,
      antialias: true,
      powerPreference: 'low-power',
    })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setClearColor(0x000000, 0)
    renderer.outputColorSpace = THREE.SRGBColorSpace
    renderer.domElement.setAttribute('aria-hidden', 'true')
    host.value.prepend(renderer.domElement)
    scene = new THREE.Scene()
    camera = new THREE.PerspectiveCamera(GLOBE_FOV, 1, 0.1, 50)
    renderCamera = camera.clone()
    camera.position.copy(overviewPosition)
    controls = new OrbitControls(camera, renderer.domElement)
    controls.addEventListener('start', cancelFlight)
    controls.enablePan = false
    controls.enableDamping = true
    controls.dampingFactor = 0.22
    controls.rotateSpeed = 0.6
    controls.zoomSpeed = 0.8
    controls.minDistance = nativeZoomDistance(host.value.clientHeight)
    controls.maxDistance = maxGlobeDistance
    controls.update()
    motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)')
    updateMotionPreference()
    motionPreference.addEventListener('change', updateMotionPreference)
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('pointerup', onPointerUp)
    renderer.domElement.addEventListener('pointercancel', cancelTap)
    renderer.domElement.addEventListener('webglcontextlost', onContextLost)
    addGlobe()
    ctxLayer = new CtxSurface(scene, (state, level) => emit('imagery', state, level), invalidate)
    rebuildMarkers()
    updateSelection()
    resizeObserver = new ResizeObserver(resize)
    resizeObserver.observe(host.value)
    if ('IntersectionObserver' in window) {
      intersectionObserver = new IntersectionObserver((entries) => {
        inView = entries[0]?.isIntersecting ?? true
        ctxLayer?.setPaused(document.hidden || !inView)
        if (!inView && frame) {
          cancelAnimationFrame(frame)
          frame = 0
        } else resume()
      })
      intersectionObserver.observe(host.value)
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    resize()
    resume()
  } catch {
    failed.value = true
    emit('basemap', 'fallback')
  }
})

watch(() => props.points, rebuildMarkers, { deep: true })
watch(
  () => props.selectedId,
  () => updateSelection(false),
)
watch(
  () => props.showCtx,
  (enabled) => {
    if (!enabled) ctxLayer?.cancelWarm()
    lastTileDistance = -1
  },
)
watch(
  () => props.showPoints,
  (visible) => {
    if (markers) markers.visible = visible
    updateSelection(false)
  },
)

onBeforeUnmount(() => {
  ctxLayer?.dispose()
  surfaceMaterial = undefined
  cancelAnimationFrame(frame)
  resizeObserver?.disconnect()
  intersectionObserver?.disconnect()
  document.removeEventListener('visibilitychange', onVisibilityChange)
  motionPreference?.removeEventListener('change', updateMotionPreference)
  controls?.removeEventListener('start', cancelFlight)
  controls?.dispose()
  if (renderer) {
    renderer.domElement.removeEventListener('pointerdown', onPointerDown)
    renderer.domElement.removeEventListener('pointerup', onPointerUp)
    renderer.domElement.removeEventListener('pointercancel', cancelTap)
    renderer.domElement.removeEventListener('webglcontextlost', onContextLost)
  }
  scene?.traverse((object) => {
    if (object instanceof THREE.Mesh) disposeMesh(object)
  })
  markers?.dispose()
  trackedTextures.forEach((texture) => texture.dispose())
  renderer?.dispose()
  renderer?.forceContextLoss()
  renderer?.domElement.remove()
})

function fallbackPosition(point: GlobePoint): Record<string, string> {
  return {
    left: `${((normalizeLongitude(point.longitude) + 180) / 360) * 100}%`,
    top: `${((90 - point.latitude) / 180) * 100}%`,
    backgroundColor: colorForType(point.type),
  }
}
</script>

<template>
  <div
    ref="host"
    class="mars-globe"
    :class="{ 'is-ready': ready, 'has-fallback': failed }"
    tabindex="0"
    role="group"
    aria-label="火星球。拖动旋转，双指或滚轮放大查看 CTX 轨道影像，方向键调整视角。"
    @keydown="onKeydown"
  >
    <div v-if="failed" class="globe-fallback">
      <p>当前设备无法显示三维球体，已切换为坐标示意。</p>
      <div class="coordinate-map" aria-label="滑坡经纬度示意图">
        <span class="map-north">90°N</span>
        <span class="map-equator">0°</span>
        <span class="map-south">90°S</span>
        <button
          v-for="point in showPoints ? usablePoints : []"
          :key="point.id"
          type="button"
          class="map-point"
          :class="{ 'is-selected': point.id === selectedId }"
          :style="fallbackPosition(point)"
          :aria-label="`${point.name || point.id}，${formatMarsCoordinate(point)}`"
          :title="`${point.name || point.id} · ${formatMarsCoordinate(point)}`"
          @click="emit('select', point.id)"
        />
      </div>
      <div class="longitude-labels"><span>180°W</span><span>0°</span><span>180°E</span></div>
    </div>
    <div v-else-if="!ready" class="globe-loading" role="status">正在准备火星球…</div>
    <template v-if="ready && !failed">
      <div class="globe-coordinate">
        <span>中心 {{ centerText }}</span>
        <button
          v-if="pinned"
          class="pin-return"
          type="button"
          aria-label="返回固定坐标"
          @click="returnToPin"
        >
          固定 {{ positionText(pinned) }} ↩
        </button>
      </div>
    </template>
    <div
      v-if="ready && !failed && scaleBar"
      class="globe-scale-bar"
      aria-label="地面比例尺"
      :title="'视野中心的近似地面距离'"
    >
      <span>{{ scaleBar.label }}</span>
      <i :style="{ width: scaleBar.width + 'px' }" aria-hidden="true"></i>
    </div>
  </div>
</template>

<style scoped>
.mars-globe {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 320px;
  overflow: hidden;
  isolation: isolate;
  outline: none;
}
.mars-globe:focus-visible {
  outline: 2px solid var(--accent, var(--color-retained-26));
  outline-offset: -3px;
  border-radius: 16px;
}
.mars-globe :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
  touch-action: none;
  cursor: grab;
}
.mars-globe :deep(canvas:active) {
  cursor: grabbing;
}
.globe-loading {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: var(--color-retained-27);
  font-size: 12px;
  pointer-events: none;
}
.pin-return {
  display: block;
  min-height: 36px;
  color: var(--accent-hover);
  pointer-events: auto;
  font: inherit;
  font-variant-numeric: tabular-nums;
}
.globe-coordinate {
  position: absolute;
  z-index: 1;
  bottom: 72px;
  left: 16px;
  pointer-events: none;
  color: var(--color-retained-28);
  font-size: 12px;
  line-height: 1.5;
  font-variant-numeric: tabular-nums;
}
.globe-scale-bar {
  position: absolute;
  right: 18px;
  bottom: 15px;
  display: grid;
  justify-items: center;
  padding: 4px 7px;
  border-radius: 4px;
  background: rgb(15 13 11 / 86%);
  color: #f8f3eb;
  font-size: 11px;
  line-height: 1.15;
  font-variant-numeric: tabular-nums;
  pointer-events: none;
}
.globe-scale-bar i {
  height: 4px;
  margin-top: 2px;
  border-inline: 1px solid currentColor;
  border-bottom: 1px solid currentColor;
}
.globe-fallback {
  position: absolute;
  inset: 18% 10% 23%;
  display: flex;
  flex-direction: column;
  justify-content: center;
}
.globe-fallback > p {
  margin: 0 0 var(--space-md);
  color: var(--color-retained-29);
  font-size: 12px;
  line-height: 1.6;
  text-align: center;
}
.coordinate-map {
  position: relative;
  width: 100%;
  aspect-ratio: 2;
  border: 1px solid var(--color-retained-30);
  border-radius: 5px;
  background-color: var(--color-retained-31);
  background-image:
    linear-gradient(var(--color-retained-32) 1px, transparent 1px),
    linear-gradient(90deg, var(--color-retained-32) 1px, transparent 1px);
  background-size: 16.666% 25%;
}
.map-point {
  position: absolute;
  width: 9px;
  height: 9px;
  padding: 0;
  border: 1px solid var(--color-retained-33);
  border-radius: 50%;
  transform: translate(-50%, -50%);
  cursor: pointer;
}
.map-point:focus-visible,
.map-point.is-selected {
  outline: 2px solid var(--color-retained-34);
  outline-offset: 3px;
  z-index: 1;
}
.map-north,
.map-equator,
.map-south {
  position: absolute;
  left: -29px;
  color: var(--color-retained-29);
  font-size: 12px;
  transform: translateY(-50%);
}
.map-north {
  top: 0;
}
.map-equator {
  top: 50%;
}
.map-south {
  top: 100%;
}
.longitude-labels {
  display: flex;
  justify-content: space-between;
  margin-top: var(--space-xs);
  color: var(--color-retained-29);
  font-size: 12px;
}
@media (max-width: 380px) {
  .globe-coordinate {
    bottom: 52px;
    left: 18px;
    right: auto;
  }
}
</style>
