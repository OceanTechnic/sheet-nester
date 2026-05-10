import {
  ActionIcon,
  Alert,
  Box,
  Group,
  Loader,
  Paper,
  SegmentedControl,
  Stack,
  Text,
  Tooltip,
} from '@mantine/core'
import { useElementSize, useFullscreen } from '@mantine/hooks'
import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import {
  createThreeObjectsFromDXF,
  loadDefaultFont,
  parseDxfAsync,
  useCamera,
  useControls,
} from 'dxf-render'

type CadPreviewProps = {
  svgUrl: string | null
  dxfUrl: string | null
  title: string
  minHeight?: number
}

type PreviewMode = 'svg' | 'dxf'

type DxfCanvasProps = {
  dxfUrl: string
  title: string
  minHeight?: number
}

function DxfCanvas({ dxfUrl, title, minHeight = 320 }: DxfCanvasProps) {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isDark, setIsDark] = useState(true)
  const [zoomLabel, setZoomLabel] = useState('100 %')
  const [fileName, setFileName] = useState('')
  const { ref: shellRef, toggle: toggleFullscreen, fullscreen } = useFullscreen<HTMLDivElement>()
  const { ref: canvasHostRef, width, height } = useElementSize()

  const rendererRef = useRef<THREE.WebGLRenderer | null>(null)
  const sceneRef = useRef<THREE.Scene | null>(null)
  const cameraRef = useRef<THREE.OrthographicCamera | null>(null)
  const groupRef = useRef<THREE.Group | null>(null)
  const controlsRef = useRef<ReturnType<ReturnType<typeof useControls>['getControls']>>(null)
  const animationFrameRef = useRef<number>(0)
  const boxRef = useRef<THREE.Box3 | null>(null)

  const backgroundColor = isDark ? 0x111827 : 0xf8f9fa

  function applyTighterFit() {
    const camera = cameraRef.current
    const box = boxRef.current
    if (!camera || !box) {
      return
    }
    const cameraTools = useCamera()
    cameraTools.fitCameraToBox(box, camera)
    camera.zoom *= 1.12
    camera.updateProjectionMatrix()
    controlsRef.current?.update()
    const zoom = Number.isFinite(camera.zoom) ? camera.zoom : 1
    setZoomLabel(`${(zoom * 100).toFixed(0)} %`)
  }

  useEffect(() => {
    const parts = dxfUrl.split('/')
    setFileName(parts[parts.length - 1] ?? title)
  }, [dxfUrl, title])

  useEffect(() => {
    const host = canvasHostRef.current
    if (!host) {
      return undefined
    }

    let disposed = false
    const controlTools = useControls()

    async function run() {
      setLoading(true)
      setError(null)

      try {
        const response = await fetch(dxfUrl)
        if (!response.ok) {
          throw new Error('DXF subor sa nepodarilo nacitat.')
        }
        const dxfText = await response.text()
        if (disposed) {
          return
        }

        await loadDefaultFont()
        if (disposed) {
          return
        }

        const safeWidth = Math.max(host.clientWidth, 320)
        const safeHeight = Math.max(host.clientHeight, minHeight)
        const aspect = safeWidth / safeHeight
        const frustumSize = 100

        const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
        renderer.setPixelRatio(window.devicePixelRatio || 1)
        renderer.setSize(safeWidth, safeHeight)
        renderer.setClearColor(backgroundColor, 1)
        host.replaceChildren(renderer.domElement)
        rendererRef.current = renderer

        const scene = new THREE.Scene()
        scene.background = new THREE.Color(backgroundColor)
        sceneRef.current = scene

        const camera = new THREE.OrthographicCamera(
          (frustumSize * aspect) / -2,
          (frustumSize * aspect) / 2,
          frustumSize / 2,
          frustumSize / -2,
          0.1,
          4000,
        )
        camera.position.set(0, 0, 1000)
        cameraRef.current = camera

        const dxf = await parseDxfAsync(dxfText)
        if (disposed) {
          return
        }
        const rendered = await createThreeObjectsFromDXF(dxf, { darkTheme: isDark })
        if (disposed) {
          return
        }
        const group = rendered.group
        groupRef.current = group
        scene.add(group)

        controlTools.initControls(camera, renderer.domElement)
        controlsRef.current = controlTools.getControls()

        const box = new THREE.Box3().setFromObject(group)
        boxRef.current = box
        applyTighterFit()
        controlsRef.current?.update()

        const renderLoop = () => {
          if (disposed || !rendererRef.current || !sceneRef.current || !cameraRef.current) {
            return
          }
          controlsRef.current?.update()
          rendererRef.current.render(sceneRef.current, cameraRef.current)
          zoomLabelRefresher()
          animationFrameRef.current = window.requestAnimationFrame(renderLoop)
        }

        const zoomLabelRefresher = () => {
          const activeCamera = cameraRef.current
          if (!activeCamera) {
            return
          }
          const zoom = Number.isFinite(activeCamera.zoom) ? activeCamera.zoom : 1
          setZoomLabel(`${(zoom * 100).toFixed(0)} %`)
        }

        renderLoop()
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : 'DXF preview zlyhal.')
      } finally {
        setLoading(false)
      }
    }

    void run()

    return () => {
      disposed = true
      if (animationFrameRef.current) {
        window.cancelAnimationFrame(animationFrameRef.current)
      }
      controlTools.cleanup()
      if (groupRef.current && sceneRef.current) {
        sceneRef.current.remove(groupRef.current)
      }
      rendererRef.current?.dispose()
      rendererRef.current = null
      sceneRef.current = null
      cameraRef.current = null
      groupRef.current = null
      controlsRef.current = null
      boxRef.current = null
      host.replaceChildren()
    }
  }, [backgroundColor, dxfUrl, isDark, minHeight, canvasHostRef])

  useEffect(() => {
    const host = canvasHostRef.current
    const renderer = rendererRef.current
    const scene = sceneRef.current
    const camera = cameraRef.current
    if (!host || !renderer || !scene || !camera || !width || !height) {
      return
    }
    const cameraTools = useCamera()
    cameraTools.handleResize(host, camera, renderer, scene)
  }, [height, width, canvasHostRef])

  function handleFitToView() {
    applyTighterFit()
  }

  function handleResetView() {
    controlsRef.current?.reset()
    handleFitToView()
  }

  return (
    <Paper withBorder radius="md" p="sm" ref={shellRef}>
      <Stack gap="sm">
        <Group justify="space-between" wrap="nowrap">
          <Stack gap={0}>
            <Text size="sm" fw={600}>
              DXF preview
            </Text>
            <Text size="xs" c="dimmed">
              {fileName} · {zoomLabel}
            </Text>
          </Stack>

          <Group gap="xs" wrap="nowrap">
            <Tooltip label="Priblizit na cely vykres">
              <ActionIcon variant="default" onClick={handleFitToView} aria-label="Zoom to fit">
                <Text size="xs" fw={700}>
                  Fit
                </Text>
              </ActionIcon>
            </Tooltip>
            <Tooltip label="Obnovit pohlad">
              <ActionIcon variant="default" onClick={handleResetView} aria-label="Reset view">
                <Text size="xs" fw={700}>
                  R
                </Text>
              </ActionIcon>
            </Tooltip>
            <Tooltip label={isDark ? 'Svetle pozadie' : 'Tmave pozadie'}>
              <ActionIcon variant="default" onClick={() => setIsDark((current) => !current)} aria-label="Toggle theme">
                <Text size="xs" fw={700}>
                  {isDark ? 'L' : 'D'}
                </Text>
              </ActionIcon>
            </Tooltip>
            <Tooltip label={fullscreen ? 'Zavriet fullscreen' : 'Fullscreen'}>
              <ActionIcon variant="default" onClick={toggleFullscreen} aria-label="Fullscreen">
                <Text size="xs" fw={700}>
                  FS
                </Text>
              </ActionIcon>
            </Tooltip>
          </Group>
        </Group>

        <Box
          ref={canvasHostRef}
          mih={minHeight}
          h={fullscreen ? 'calc(100vh - 120px)' : minHeight}
          style={{
            borderRadius: 'var(--mantine-radius-sm)',
            overflow: 'hidden',
            backgroundColor: isDark ? '#111827' : '#f8f9fa',
          }}
          aria-label={`${title} DXF`}
        />

        {loading ? (
          <Box style={{ display: 'grid', placeItems: 'center' }}>
            <Loader size="sm" />
          </Box>
        ) : null}

        {error ? (
          <Alert color="red" title="DXF preview zlyhal">
            {error}
          </Alert>
        ) : null}
      </Stack>
    </Paper>
  )
}

export function CadPreview({ svgUrl, dxfUrl, title, minHeight = 320 }: CadPreviewProps) {
  const availableModes = useMemo<PreviewMode[]>(() => {
    const modes: PreviewMode[] = []
    if (svgUrl) {
      modes.push('svg')
    }
    if (dxfUrl) {
      modes.push('dxf')
    }
    return modes
  }, [dxfUrl, svgUrl])
  const [mode, setMode] = useState<PreviewMode>(availableModes[0] ?? 'svg')

  useEffect(() => {
    if (!availableModes.includes(mode)) {
      setMode(availableModes[0] ?? 'svg')
    }
  }, [availableModes, mode])

  if (!availableModes.length) {
    return (
      <Box mih={minHeight} style={{ display: 'grid', placeItems: 'center' }}>
        <Text c="dimmed">Preview nie je k dispozicii.</Text>
      </Box>
    )
  }

  return (
    <Stack gap="sm">
      {availableModes.length > 1 ? (
        <SegmentedControl
          value={mode}
          onChange={(value) => setMode(value as PreviewMode)}
          data={[
            { value: 'svg', label: 'SVG preview' },
            { value: 'dxf', label: 'DXF preview' },
          ].filter((item) => availableModes.includes(item.value as PreviewMode))}
          w="fit-content"
        />
      ) : null}

      {mode === 'svg' && svgUrl ? (
        <Paper withBorder radius="md" p="sm">
          <Stack gap="xs">
            <Text size="sm" fw={600}>
              SVG preview
            </Text>
            <Box
              mih={minHeight}
              h={minHeight}
              style={{ display: 'grid', placeItems: 'center' }}
            >
              <img src={svgUrl} alt={title} style={{ width: '100%', height: '100%', objectFit: 'contain' }} />
            </Box>
          </Stack>
        </Paper>
      ) : null}

      {mode === 'dxf' && dxfUrl ? <DxfCanvas dxfUrl={dxfUrl} title={title} minHeight={minHeight} /> : null}
    </Stack>
  )
}
