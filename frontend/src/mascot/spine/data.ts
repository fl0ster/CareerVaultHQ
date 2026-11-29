/**
 * Spine 4.2 data, read from the JSON skeleton and the text atlas exported by
 * design/mascot/tools/build_rig.py. Only the subset the magpie uses is
 * supported: bones with normal inheritance, region attachments, and
 * rotate/translate/scale/attachment/rgba timelines with linear, stepped or
 * bezier curves. Anything else throws, so an unsupported rig fails loudly
 * instead of animating wrongly.
 */

/** Linear, stepped, or bezier control points in absolute time/value units (4 per value). */
export type Curve = 'linear' | 'stepped' | number[]

export type Key = { time: number; values: number[]; curve: Curve }

export type BoneTimeline = { bone: number; prop: 'rotate' | 'translate' | 'scale'; keys: Key[] }
export type AttachmentTimeline = {
  slot: number
  keys: { time: number; name: string | null }[]
}
export type ColorTimeline = { slot: number; keys: Key[] }

export type Animation = {
  name: string
  duration: number
  bones: BoneTimeline[]
  attachments: AttachmentTimeline[]
  colors: ColorTimeline[]
}

export type BoneData = {
  name: string
  parent: number
  x: number
  y: number
  rotation: number
  scaleX: number
  scaleY: number
}

export type Region = { x: number; y: number; w: number; h: number }

export type RegionAttachment = {
  region: Region
  x: number
  y: number
  rotation: number
  scaleX: number
  scaleY: number
  width: number
  height: number
}

export type SlotData = {
  name: string
  bone: number
  attachment: string | null
  /** RGBA, 0..1. Only alpha is rendered. */
  color: number[]
  attachments: Record<string, RegionAttachment>
}

export type SkeletonData = {
  frame: { x: number; y: number; width: number; height: number }
  bones: BoneData[]
  slots: SlotData[]
  animations: Record<string, Animation>
}

type Json = Record<string, unknown>

function fail(msg: string): never {
  throw new Error(`magpie rig: ${msg}`)
}

/** Spine 4 text atlas (one page): region name -> bounds on the page. */
export function parseAtlas(text: string): Record<string, Region> {
  const regions: Record<string, Region> = {}
  let current: string | null = null
  const lines = text.split(/\r?\n/).map((l) => l.trim())
  // The first block is the page: its file name, then key:value lines.
  let i = 1
  while (i < lines.length && lines[i].includes(':')) i++
  for (; i < lines.length; i++) {
    const line = lines[i]
    if (!line) continue
    const colon = line.indexOf(':')
    if (colon < 0) {
      current = line
      continue
    }
    const key = line.slice(0, colon).trim()
    const value = line.slice(colon + 1).split(',').map((v) => Number(v.trim()))
    if (!current) fail(`atlas value before a region name: ${line}`)
    if (key === 'bounds') {
      regions[current] = { x: value[0], y: value[1], w: value[2], h: value[3] }
    } else if (key === 'rotate' || key === 'offsets') {
      fail(`atlas "${key}" is not supported (region ${current})`)
    }
  }
  return regions
}

function hexColor(hex: string): number[] {
  const out = [1, 1, 1, 1]
  for (let i = 0; i < 4 && i * 2 < hex.length; i++) {
    out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16) / 255
  }
  return out
}

function readCurve(raw: unknown, values: number): Curve {
  if (raw === undefined) return 'linear'
  if (raw === 'stepped') return 'stepped'
  if (Array.isArray(raw) && raw.length === values * 4) return raw as number[]
  return fail(`unsupported curve ${JSON.stringify(raw)}`)
}

function readKeys(raw: Json[], fields: string[], defaults: number[]): Key[] {
  return raw.map((k) => ({
    time: (k.time as number | undefined) ?? 0,
    values: fields.map((f, i) => (k[f] as number | undefined) ?? defaults[i]),
    curve: readCurve(k.curve, fields.length),
  }))
}

export function parseSkeleton(json: Json, atlas: Record<string, Region>): SkeletonData {
  const skel = json.skeleton as Json
  const bonesRaw = json.bones as Json[]
  const boneIndex = new Map<string, number>()
  const bones: BoneData[] = bonesRaw.map((b, i) => {
    boneIndex.set(b.name as string, i)
    if (b.transform && b.transform !== 'normal') fail(`bone ${b.name}: inherit ${b.transform}`)
    if (b.shearX || b.shearY) fail(`bone ${b.name}: shear is not supported`)
    return {
      name: b.name as string,
      parent: b.parent ? (boneIndex.get(b.parent as string) ?? fail(`parent ${b.parent}`)) : -1,
      x: (b.x as number) ?? 0,
      y: (b.y as number) ?? 0,
      rotation: (b.rotation as number) ?? 0,
      scaleX: (b.scaleX as number) ?? 1,
      scaleY: (b.scaleY as number) ?? 1,
    }
  })

  const skins = json.skins as Json[]
  const skin = (skins.find((s) => s.name === 'default')?.attachments ?? {}) as Record<
    string,
    Record<string, Json>
  >
  const slotIndex = new Map<string, number>()
  const slots: SlotData[] = (json.slots as Json[]).map((s, i) => {
    const name = s.name as string
    slotIndex.set(name, i)
    const attachments: Record<string, RegionAttachment> = {}
    for (const [attName, a] of Object.entries(skin[name] ?? {})) {
      if (a.type && a.type !== 'region') fail(`attachment ${attName}: type ${a.type}`)
      const path = (a.path as string) ?? attName
      const region = atlas[path] ?? fail(`region ${path} is missing from the atlas`)
      attachments[attName] = {
        region,
        x: (a.x as number) ?? 0,
        y: (a.y as number) ?? 0,
        rotation: (a.rotation as number) ?? 0,
        scaleX: (a.scaleX as number) ?? 1,
        scaleY: (a.scaleY as number) ?? 1,
        width: (a.width as number) ?? region.w,
        height: (a.height as number) ?? region.h,
      }
    }
    return {
      name,
      bone: boneIndex.get(s.bone as string) ?? fail(`slot ${name}: bone ${s.bone}`),
      attachment: (s.attachment as string) ?? null,
      color: hexColor((s.color as string) ?? 'ffffffff'),
      attachments,
    }
  })

  const animations: Record<string, Animation> = {}
  for (const [name, raw] of Object.entries((json.animations ?? {}) as Record<string, Json>)) {
    const anim: Animation = { name, duration: 0, bones: [], attachments: [], colors: [] }
    for (const [boneName, timelines] of Object.entries((raw.bones ?? {}) as Record<string, Json>)) {
      const bone = boneIndex.get(boneName) ?? fail(`animation ${name}: bone ${boneName}`)
      for (const [prop, keys] of Object.entries(timelines as Record<string, Json[]>)) {
        if (prop === 'rotate') {
          anim.bones.push({ bone, prop, keys: readKeys(keys, ['value'], [0]) })
        } else if (prop === 'translate') {
          anim.bones.push({ bone, prop, keys: readKeys(keys, ['x', 'y'], [0, 0]) })
        } else if (prop === 'scale') {
          anim.bones.push({ bone, prop, keys: readKeys(keys, ['x', 'y'], [1, 1]) })
        } else {
          fail(`animation ${name}: bone timeline ${prop}`)
        }
      }
    }
    for (const [slotName, timelines] of Object.entries((raw.slots ?? {}) as Record<string, Json>)) {
      const slot = slotIndex.get(slotName) ?? fail(`animation ${name}: slot ${slotName}`)
      for (const [prop, keys] of Object.entries(timelines as Record<string, Json[]>)) {
        if (prop === 'attachment') {
          anim.attachments.push({
            slot,
            keys: keys.map((k) => ({
              time: (k.time as number) ?? 0,
              name: (k.name as string | null) ?? null,
            })),
          })
        } else if (prop === 'rgba') {
          anim.colors.push({
            slot,
            keys: keys.map((k) => ({
              time: (k.time as number) ?? 0,
              values: hexColor(k.color as string),
              curve: readCurve(k.curve, 4),
            })),
          })
        } else {
          fail(`animation ${name}: slot timeline ${prop}`)
        }
      }
    }
    for (const k of Object.keys(raw)) {
      if (k !== 'bones' && k !== 'slots') fail(`animation ${name}: ${k} timelines`)
    }
    const times = [
      ...anim.bones.flatMap((t) => t.keys.map((k) => k.time)),
      ...anim.attachments.flatMap((t) => t.keys.map((k) => k.time)),
      ...anim.colors.flatMap((t) => t.keys.map((k) => k.time)),
    ]
    anim.duration = Math.max(0, ...times)
    animations[name] = anim
  }

  return {
    frame: {
      x: skel.x as number,
      y: skel.y as number,
      width: skel.width as number,
      height: skel.height as number,
    },
    bones,
    slots,
    animations,
  }
}
