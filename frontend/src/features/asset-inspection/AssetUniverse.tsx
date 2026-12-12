import { useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { Minus, Plus, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui';
import { categoryVisual } from '@/features/asset-library/category-visuals';
import type { DependencyGraph, DependencyNode } from '@/types/api';
import { indexTraversal, nodeName } from './inspection-model';
import { TraversalList, TraversalNodeDetails, TraversalSummary } from './TraversalContents';

const width = 760;
const height = 460;
const maxPlottedNodes = 28;
const maxPlottedEdges = 64;
const minZoom = 0.75;
const maxZoom = 3;
type Point = { x: number; y: number };
type Camera = Point & { zoom: number };
const initialCamera: Camera = { x: width / 2, y: height / 2, zoom: 1 };

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

function layout(graph: DependencyGraph, selected: DependencyNode) {
  const layers = new Map<number, DependencyNode[]>();
  const root = graph.nodes.find((node) => node.id === graph.root_asset_id);
  const neighbors = graph.nodes
    .filter((node) => node.id !== graph.root_asset_id)
    .toSorted((a, b) => a.depth - b.depth)
    .slice(0, maxPlottedNodes - 1);
  if (selected.id !== graph.root_asset_id && !neighbors.some((node) => node.id === selected.id)) {
    neighbors.splice(maxPlottedNodes - 2, 1, selected);
  }

  for (const node of neighbors) {
    const group = layers.get(node.depth);
    if (group) group.push(node);
    else layers.set(node.depth, [node]);
  }

  const positions = new Map<string, Point>();
  if (root) positions.set(root.id, initialCamera);
  const depths = [...layers.keys()].sort((a, b) => a - b);
  depths.forEach((depth, ring) => {
    const group = layers.get(depth)!;
    const fraction = depths.length === 1 ? 1 : 0.34 + (0.66 * ring) / (depths.length - 1);
    group.forEach((node, index) => {
      const angle = (index * Math.PI * 2) / group.length - Math.PI / 2 + ring * 0.31;
      positions.set(node.id, {
        x: initialCamera.x + 315 * fraction * Math.cos(angle),
        y: initialCamera.y + 180 * fraction * Math.sin(angle),
      });
    });
  });

  return { nodes: root ? [root, ...neighbors] : neighbors, positions };
}

function edgePath(from: Point, to: Point) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const length = Math.hypot(dx, dy);
  if (length === 0) {
    return 'M ' + (from.x - 8) + ' ' + (from.y - 9) + ' c -30 -35 45 -42 20 -4';
  }
  const margin = Math.min(15, length / 3);
  const unitX = dx / length;
  const unitY = dy / length;
  const startX = from.x + unitX * margin;
  const startY = from.y + unitY * margin;
  const endX = to.x - unitX * margin;
  const endY = to.y - unitY * margin;
  return (
    'M ' +
    startX +
    ' ' +
    startY +
    ' Q ' +
    ((startX + endX) / 2 - unitY * 9) +
    ' ' +
    ((startY + endY) / 2 + unitX * 9) +
    ' ' +
    endX +
    ' ' +
    endY
  );
}

export function AssetUniverse({ graph }: { graph: DependencyGraph }) {
  const index = useMemo(() => indexTraversal(graph), [graph]);
  const [selection, setSelection] = useState(graph.root_asset_id);
  const [camera, setCamera] = useState(initialCamera);
  const [showList, setShowList] = useState(false);
  const drag = useRef<{ id: number; x: number; y: number; camera: Camera; scale: number } | null>(
    null,
  );
  const markerId = useId();
  const instructionsId = useId();
  const selected = index.nodes.get(selection) ?? index.nodes.get(graph.root_asset_id);
  const plotted = useMemo(
    () => (selected ? layout(graph, selected) : undefined),
    [graph, selected],
  );
  const edges = useMemo(
    () =>
      plotted
        ? graph.edges
            .filter(
              (edge) => plotted.positions.has(edge.source) && plotted.positions.has(edge.target),
            )
            .slice(0, maxPlottedEdges)
        : [],
    [graph.edges, plotted],
  );
  const legend = useMemo(
    () =>
      new Map(
        plotted?.nodes.flatMap(({ asset }) =>
          asset ? [[asset.category.slug, asset.category.name] as const] : [],
        ) ?? [],
      ),
    [plotted],
  );
  if (!selected || !plotted) return <p>The traversal returned no selectable nodes.</p>;
  const viewWidth = width / camera.zoom;
  const viewHeight = height / camera.zoom;
  const move = (origin: Camera, dx: number, dy: number) =>
    setCamera({
      x: clamp(origin.x + dx, -width / 4, width * 1.25),
      y: clamp(origin.y + dy, -height / 4, height * 1.25),
      zoom: origin.zoom,
    });

  function startDrag(event: PointerEvent<SVGSVGElement>) {
    if (event.button !== 0) return;
    const scale = viewWidth / Math.max(1, event.currentTarget.getBoundingClientRect().width);
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, camera, scale };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  }

  function dragMap(event: PointerEvent<SVGSVGElement>) {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    move(
      start.camera,
      (start.x - event.clientX) * start.scale,
      (start.y - event.clientY) * start.scale,
    );
  }

  function keyboardPan(event: KeyboardEvent<HTMLDivElement>) {
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    const step = 42 / camera.zoom;
    const dx = event.key === 'ArrowLeft' ? -step : event.key === 'ArrowRight' ? step : 0;
    const dy = event.key === 'ArrowUp' ? -step : event.key === 'ArrowDown' ? step : 0;
    move(camera, dx, dy);
  }

  const zoom = (factor: number) =>
    setCamera((current) => ({
      ...current,
      zoom: clamp(current.zoom * factor, minZoom, maxZoom),
    }));

  return (
    <>
      <TraversalSummary graph={graph} />
      <div className="inspection-controls" role="group" aria-label="Map controls">
        <Button
          variant="secondary"
          className="inspection-button--small"
          aria-label="Zoom in"
          disabled={camera.zoom >= maxZoom}
          onClick={() => zoom(1.25)}
        >
          <Plus size={16} aria-hidden="true" /> Zoom in
        </Button>
        <Button
          variant="secondary"
          className="inspection-button--small"
          aria-label="Zoom out"
          disabled={camera.zoom <= minZoom}
          onClick={() => zoom(0.8)}
        >
          <Minus size={16} aria-hidden="true" /> Zoom out
        </Button>
        <Button
          variant="secondary"
          className="inspection-button--small"
          onClick={() => setCamera(initialCamera)}
        >
          <RotateCcw size={15} aria-hidden="true" /> Reset view
        </Button>
        <span aria-live="polite">{Math.round(camera.zoom * 100)}% zoom</span>
      </div>
      <p className="inspection-note" id={instructionsId}>
        Drag the map or focus it and use the arrow keys to pan. Use the list to select nodes with
        the keyboard. Map shows {plotted.nodes.length} of {graph.nodes.length} nodes and{' '}
        {edges.length} of {graph.edges.length} edges returned.
      </p>
      <div
        className="inspection-map"
        tabIndex={0}
        role="region"
        aria-label="Dependency map"
        aria-describedby={instructionsId}
        onKeyDown={keyboardPan}
      >
        <svg
          aria-hidden="true"
          viewBox={[
            camera.x - viewWidth / 2,
            camera.y - viewHeight / 2,
            viewWidth,
            viewHeight,
          ].join(' ')}
          onPointerDown={startDrag}
          onPointerMove={dragMap}
          onPointerUp={() => {
            drag.current = null;
          }}
          onPointerCancel={() => {
            drag.current = null;
          }}
          onLostPointerCapture={() => {
            drag.current = null;
          }}
        >
          <defs>
            <marker
              id={markerId}
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
              markerUnits="userSpaceOnUse"
              viewBox="0 0 8 8"
            >
              <path d="M0 0 8 4 0 8z" fill="var(--ink)" />
            </marker>
          </defs>
          {edges.map((edge) => (
            <path
              key={edge.id}
              className="inspection-map__edge"
              data-status={edge.resolution_status}
              data-cycle={edge.cyclic}
              markerEnd={'url(#' + markerId + ')'}
              d={edgePath(plotted.positions.get(edge.source)!, plotted.positions.get(edge.target)!)}
            />
          ))}
          {plotted.nodes.map((node) => {
            const point = plotted.positions.get(node.id)!;
            const name = nodeName(node);
            const root = node.id === graph.root_asset_id;
            const active = node.id === selected.id;
            return (
              <g
                key={node.id}
                className="inspection-map__node"
                data-kind={node.kind}
                data-root={root}
                data-selected={active}
                data-tone={node.asset ? categoryVisual(node.asset.category.slug).tone : undefined}
                transform={'translate(' + point.x + ' ' + point.y + ')'}
                onPointerDown={(event) => event.stopPropagation()}
                onClick={() => setSelection(node.id)}
              >
                <title>{name}</title>
                <circle r="17" className="inspection-map__hit" />
                {(root || active) && <circle r="15" className="inspection-map__halo" />}
                <circle r={root ? 11 : 9} className="inspection-map__dot" />
                {(root || active || plotted.nodes.length < 13) && (
                  <text y="25" textAnchor="middle">
                    {name.length > 21 ? name.slice(0, 20) + '…' : name}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
      <div className="inspection-map__legend" aria-label="Map legend">
        <span>◎ Current asset</span>
        <span>→ Source depends on target</span>
        <span>Dashed arrows: references without a linked asset</span>
        <span>Pink lines: cycle edges</span>
        {[...legend].map(([slug, name]) => (
          <span key={slug} className="arca-category-label" data-tone={categoryVisual(slug).tone}>
            {name}
          </span>
        ))}
      </div>
      <section className="inspection-map__selection" aria-label="Selected map node">
        <h3 aria-live="polite">{nodeName(selected)}</h3>
        <TraversalNodeDetails key={selected.id} node={selected} graph={graph} index={index} />
      </section>
      <details
        className="inspection-map__alternative"
        onToggle={(event) => setShowList(event.currentTarget.open)}
      >
        <summary>Dependency list and keyboard selection</summary>
        {showList && (
          <TraversalList graph={graph} index={index} onSelect={(node) => setSelection(node.id)} />
        )}
      </details>
    </>
  );
}
