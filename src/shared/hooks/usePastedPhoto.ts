import { useState, type ClipboardEvent } from 'react'
import { uploadAsset } from '../api'

const extensions: Record<string, string> = {
  'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif',
}
const maxBytes = 4 * 1024 * 1024
const uploads = new WeakMap<File, {projectId: number; path: Promise<string>}>()

export function usePastedPhoto() {
  const [file, setFile] = useState<File>()
  const [error, setError] = useState('')

  function paste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const image = Array.from(event.clipboardData.files).find(item => item.type.startsWith('image/'))
    if (!image) return
    event.preventDefault()
    if (!Object.hasOwn(extensions, image.type)) {
      setError('Поддерживаются PNG, JPG, WebP и GIF.')
    } else if (!image.size || image.size > maxBytes) {
      setError('Размер фото должен быть до 4 МБ.')
    } else {
      setFile(image)
      setError('')
    }
  }

  function remove() {
    setFile(undefined)
    setError('')
  }

  return {file, error, paste, remove}
}

export function uploadChatPhoto(projectId: number, image: File): Promise<string> {
  const previous = uploads.get(image)
  if (previous?.projectId === projectId) return previous.path
  const named = new File([image], 'photo.' + extensions[image.type], {type: image.type})
  const path = uploadAsset(projectId, named).then(result => result.path as string).catch(error => {
    uploads.delete(image)
    throw error
  })
  uploads.set(image, {projectId, path})
  return path
}
