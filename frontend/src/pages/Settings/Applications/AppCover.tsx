// An application's picture: one its catalogue ships (served by Liberty — an admin route, so fetched with the session
// and shown from memory; never a picture from outside), else a cover drawn from the theme's colours, always the same
// for the same application.
import { useEffect, useState } from 'react'
import styled from '@emotion/styled'
import { apiFetch } from '../../../api/client'
import { coverTone, pictureUrl, type CoverTone } from '../../../services/applications'
import { colors, radius } from '../../../theme'

/** The picture *file* of *app*'s catalogue as an object URL (null while it comes, or when it cannot be read). */
export function usePicture(app: string, file: string | null | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    setUrl(null)
    if (!file) return
    let on = true
    let made = ''
    apiFetch(pictureUrl(app, file))
      .then((res) => (res.ok ? res.blob() : null))
      .then((blob) => { if (on && blob) { made = URL.createObjectURL(blob); setUrl(made) } })
      .catch(() => undefined)
    return () => { on = false; if (made) URL.revokeObjectURL(made) }
  }, [app, file])
  return url
}

const Drawn = styled.div<{ $tone: CoverTone; $h: number | string }>`
  position: relative; flex-shrink: 0; height: ${(p) => (typeof p.$h === 'number' ? `${p.$h}px` : p.$h)}; overflow: hidden; display: flex; align-items: flex-end; justify-content: center;
  background: linear-gradient(135deg, ${(p) => colors[p.$tone].bg}, ${colors.bg.input} 80%);
  border-bottom: 1px solid ${(p) => colors[p.$tone].border};
  & .win { width: 86%; height: 78%; border-radius: ${radius.md} ${radius.md} 0 0; border: 1px solid ${(p) => colors[p.$tone].border};
    border-bottom: none; background: ${colors.bg.input}; padding: 10px 12px; display: flex; flex-direction: column; gap: 7px; }
  & .tabs { display: flex; gap: 8px; margin-bottom: 4px; }
  & .tabs i { width: 22%; height: 12px; border-radius: ${radius.sm}; background: ${(p) => colors[p.$tone].border}; }
  & .line { height: 4px; border-radius: 2px; background: ${(p) => colors[p.$tone].border}; opacity: 0.7; }
`
const Shot = styled.div<{ $h: number }>`
  height: ${(p) => p.$h}px; overflow: hidden; background: ${colors.bg.input}; border-bottom: 1px solid ${colors.border};
  & img { width: 100%; height: 100%; object-fit: cover; object-position: top left; display: block; }
`

/** A cover drawn from the theme: a window of the application in its colour. */
export function DrawnCover({ app, height }: { app: string; height: number | string }) {
  return (
    <Drawn $tone={coverTone(app)} $h={height} aria-hidden>
      <div className="win">
        <div className="tabs"><i /><i /><i /></div>
        {['70%', '100%', '85%', '60%'].map((w, i) => <div key={i} className="line" style={{ width: w }} />)}
      </div>
    </Drawn>
  )
}

/** The card's cover: the catalogue's first picture, else the drawn one. */
export function AppCover({ app, file, alt, height = 130 }: { app: string; file: string | null | undefined; alt: string; height?: number }) {
  const url = usePicture(app, file)
  if (!url) return <DrawnCover app={app} height={height} />
  return <Shot $h={height}><img src={url} alt={alt} /></Shot>
}
