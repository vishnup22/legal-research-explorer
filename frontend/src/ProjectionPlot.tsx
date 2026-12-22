import { useMemo } from 'react'
import type { ProjectionResponse } from './api'
import { paragraphLabel, shortName } from './text'

type Point = ProjectionResponse['points'][number]

const WIDTH = 640
const HEIGHT = 400
const PAD = 24

export function ProjectionPlot({ points, selected, onSelect }: {
  points: Point[]
  selected: Point | null
  onSelect: (point: Point) => void
}) {
  const scaled = useMemo(() => {
    const xs = points.map((point) => point.x)
    const ys = points.map((point) => point.y)
    const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    return points.map((point) => ({
      point,
      cx: PAD + ((point.x - minX) / (maxX - minX || 1)) * (WIDTH - 2 * PAD),
      cy: HEIGHT - PAD - ((point.y - minY) / (maxY - minY || 1)) * (HEIGHT - 2 * PAD),
    }))
  }, [points])

  return (
    <svg className="projection" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="group" aria-label={`Map of ${points.length} passages`}>
      {scaled.map(({ point, cx, cy }) => {
        const state =
          point.chunk_id === selected?.chunk_id ? 'selected' : point.document_id === selected?.document_id ? 'same' : ''
        const name = `${shortName(point.citation)}, ${paragraphLabel(point.chunk_id)}`
        return (
          <circle
            key={point.chunk_id}
            className={state}
            cx={cx}
            cy={cy}
            r={state === 'selected' ? 9 : 6.5}
            role="button"
            tabIndex={0}
            aria-label={name}
            onClick={() => onSelect(point)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                onSelect(point)
              }
            }}
          >
            <title>{name}</title>
          </circle>
        )
      })}
    </svg>
  )
}
