import { publicAssetUrl } from './publicAssets'
import { slideTypes, type SlideType } from '../types'

export interface DetectionExample {
  sourceId: number
  imagePath: string
  width: number
  height: number
  box: [number, number, number, number]
  prediction: SlideType
}

export async function fetchDetectionExample(signal: AbortSignal): Promise<DetectionExample | null> {
  const response = await fetch(publicAssetUrl('/detection-example/v1.json'), { signal })
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json'))
    return null
  const example = (await response.json()) as DetectionExample | null
  if (
    !example ||
    !Number.isSafeInteger(example.sourceId) ||
    example.sourceId <= 0 ||
    typeof example.imagePath !== 'string' ||
    !/^\/detection-example\/ctx-\d+-[a-f0-9]{12}\.png$/.test(example.imagePath) ||
    !Number.isSafeInteger(example.width) ||
    !Number.isSafeInteger(example.height) ||
    !slideTypes.includes(example.prediction) ||
    !Array.isArray(example.box) ||
    example.box.length !== 4 ||
    !example.box.every(Number.isSafeInteger)
  )
    return null
  const [x0, y0, x1, y1] = example.box
  if (x0 < 0 || x1 <= x0 || x1 > example.width || y0 < 0 || y1 <= y0 || y1 > example.height)
    return null
  return example
}
