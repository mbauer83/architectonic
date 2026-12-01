export const relativePathBetweenArtifacts = (fromPath, toPath) => {
  const fromDir = (fromPath ?? '').split('/').filter(Boolean).slice(0, -1)
  const toParts = (toPath ?? '').split('/').filter(Boolean)

  let index = 0
  while (index < fromDir.length && index < toParts.length && fromDir[index] === toParts[index]) index += 1

  const up = new Array(fromDir.length - index).fill('..')
  const down = toParts.slice(index)
  return [...up, ...down].join('/') || toParts[toParts.length - 1] || ''
}

export const toSectionAnchor = (section) =>
  String(section ?? '').toLowerCase().replace(/\s+/g, '-').replace(/[^\w-]/g, '')

export const buildReferenceMarkdown = ({ currentPath, targetPath, title, section }) => {
  const href = relativePathBetweenArtifacts(currentPath, targetPath)
  const suffix = section ? `#${toSectionAnchor(section)}` : ''
  const label = section ? `${title} - ${section}` : title
  return `[${label}](${href}${suffix})`
}

export const draftDocumentPath = (docType, subdirectory, collection) =>
  ['docs', subdirectory || docType || 'draft', collection, '__draft__.md'].filter(Boolean).join('/')
