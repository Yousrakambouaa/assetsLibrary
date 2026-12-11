export function clamp(value: number, minimum: number, maximum: number) {
  return Math.min(maximum, Math.max(minimum, value));
}
export function sceneMetrics(
  viewportWidth: number,
  viewportHeight: number,
  headerHeight: number,
  worldWidth: number,
  worldHeight: number,
) {
  const height = Math.max(1, viewportHeight - headerHeight);
  // Fit the full entrance height with room for guidance, including small laptops.
  const scale = Math.max(0.01, Math.min(viewportWidth / 1740, (height - 80) / (worldHeight + 40)));
  return { height, scale, width: worldWidth * scale, sceneHeight: worldHeight * scale };
}
export function horizontalTravel(sceneWidth: number, viewportWidth: number) {
  return Math.max(0, sceneWidth - viewportWidth);
}
export function scrollForPosition(left: number, travel: number, start: number, end: number) {
  return start + (travel ? clamp(left / travel, 0, 1) : 0) * (end - start);
}
export function focusDistance(
  left: number,
  right: number,
  current: number,
  viewportWidth: number,
  travel: number,
) {
  const margin = Math.min(40, viewportWidth * 0.05);
  if (left >= current + margin && right <= current + viewportWidth - margin) return current;
  return clamp((left + right - viewportWidth) / 2, 0, travel);
}
