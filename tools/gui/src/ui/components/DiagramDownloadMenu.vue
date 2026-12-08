<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
/**
 * The download menu, integrated for a persisted diagram: it knows where a diagram's bytes live.
 *
 * The split is between what the affordance *is* — a ↓ that unfolds into the formats on offer,
 * which `DownloadMenu` owns and any surface can mount — and what downloading *means here*, which
 * differs per surface and is configuration. Two surfaces offer a persisted diagram's download, so
 * that meaning is stated once, here, and they pass an id rather than each repeating a handler and
 * an address. The graph explorer mounts the plain menu directly: its meaning has one caller, and a
 * wrapper for one caller is ceremony.
 *
 * A surface showing an ad-hoc reading passes its lens, and the download then exports *that* picture.
 * The lens travels as the same query parameters the display asked for, so the export is not a second
 * rendering that agrees today — it is the same render, requested as an attachment.
 *
 * Where the diagram's type allows it (`leaves_as_portable_file`), the portable file is offered too: the
 * stored diagram with its reader, in one HTML file. It takes no lens — it is drawn from the stored diagram
 * on the server, never from what a reader styled — and every one made is on record.
 */
import DownloadMenu from './DownloadMenu.vue'
import { EMPTY_READING_LENS, lensParams, type ReadingLens } from '../../domain/readingLens'
import { PICTURE_FORMATS, type DownloadFormat } from '../lib/downloadFormats'

const props = withDefaults(defineProps<{ diagramId: string; lens?: ReadingLens; portable?: boolean }>(), {
  lens: () => EMPTY_READING_LENS, portable: false,
})
const formats = (): readonly DownloadFormat[] => (props.portable ? [...PICTURE_FORMATS, 'html'] : PICTURE_FORMATS)

const download = (format: DownloadFormat) => {
  const address = encodeURIComponent(props.diagramId)
  if (format === 'html') {
    window.location.href = apiUrl(`/api/diagrams/${address}/portable`)
    return
  }
  const params = new URLSearchParams({ format })
  for (const [key, value] of Object.entries(lensParams(props.lens) ?? {})) {
    if (Array.isArray(value)) value.forEach((member: string) => params.append(key, member))
    else if (value !== '') params.set(key, value as string)
  }
  window.location.href =
    apiUrl(`/api/diagrams/${address}/download?${params.toString()}`)
}
</script>

<template>
  <DownloadMenu
    :formats="formats()"
    @select="download"
  />
</template>
