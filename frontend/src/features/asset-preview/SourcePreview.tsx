import { useMemo, useState } from 'react';
import { Link } from 'react-router';
import { Button } from '@/components/ui';
import { CopyValue, InspectionPager } from '@/features/asset-inspection/InspectionControls';

const linePageSize = 250;
const tokenPattern =
  /(\/\/.*|#.*|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\b(?:using|public|private|protected|class|void|namespace|return|new|if|else|foreach|static|true|false|null|Shader|Properties|Pass)\b|\b\d+(?:\.\d+)?\b)/g;

function highlight(line: string) {
  return line
    .slice(0, 16000)
    .split(tokenPattern)
    .map((part, index) =>
      index % 2 ? (
        <span
          key={index}
          className="preview-token"
          data-token={
            part.startsWith('//') || part.startsWith('#')
              ? 'comment'
              : /^["']/.test(part)
                ? 'string'
                : 'keyword'
          }
        >
          {part}
        </span>
      ) : (
        part
      ),
    );
}

type UnityObject = {
  id: string;
  type: string;
  name: string;
  fields: [string, string][];
  parent?: string;
  owner?: string;
};
const maxObjects = 500;
const unityTypes: Record<string, string> = {
  '1': 'GameObject',
  '4': 'Transform',
  '21': 'Material',
  '23': 'MeshRenderer',
  '33': 'MeshFilter',
  '74': 'AnimationClip',
  '91': 'AnimatorController',
  '95': 'Animator',
  '114': 'MonoBehaviour',
  '224': 'RectTransform',
};

function summarize(source: string) {
  const objects: UnityObject[] = [];
  const guids = new Set<string>();
  let current: UnityObject | undefined;
  let limited = false;
  for (const line of source.split(/\r?\n/)) {
    const header = /^--- !u!(\d+) &(-?\d+)(?: stripped)?\s*$/.exec(line);
    if (header) {
      if (objects.length === maxObjects) {
        limited = true;
        break;
      }
      current = {
        id: header[2],
        type: unityTypes[header[1]] ?? 'Unity type ' + header[1],
        name: '',
        fields: [],
      };
      objects.push(current);
      continue;
    }
    if (!current) continue;
    const field = /^ {2,12}(?:- )?([\w.]+):\s*(.{1,320})$/.exec(line);
    if (field) {
      const [, key, value] = field;
      if (key === 'm_Name') current.name = value;
      if (key === 'm_Father') current.parent = /fileID:\s*(-?\d+)/.exec(value)?.[1];
      if (key === 'm_GameObject') current.owner = /fileID:\s*(-?\d+)/.exec(value)?.[1];
      if (current.fields.length < 28) current.fields.push([key, value]);
    }
    for (const match of line.matchAll(/\bguid:\s*([a-f0-9]{32})\b/gi)) {
      if (guids.size < 120) guids.add(match[1].toLowerCase());
    }
  }
  return { objects, guids: [...guids], limited };
}

function UnitySummary({ source }: { source: string }) {
  const data = useMemo(() => summarize(source), [source]);
  const [page, setPage] = useState(0);
  const labels = useMemo(
    () => new Map(data.objects.map((object) => [object.id, object])),
    [data.objects],
  );
  const objectLabel = (id: string) => {
    const node = labels.get(id);
    return node?.name || (node?.owner && labels.get(node.owner)?.name) || id;
  };
  return (
    <div className="preview-unity">
      <p>
        Parsed serialization · {data.objects.length} objects in this excerpt
        {data.limited ? ' (inspection limit reached)' : ''}.
      </p>
      {!data.objects.length && (
        <p>
          No recognizable Unity object records were found. Open Source to inspect the text excerpt.
        </p>
      )}
      <ul>
        {data.objects.slice(page * 15, (page + 1) * 15).map((object) => (
          <li key={object.id}>
            <details>
              <summary>
                {object.type} · {objectLabel(object.id)}
              </summary>
              <dl>
                <div>
                  <dt>File ID</dt>
                  <dd>{object.id}</dd>
                </div>
                {object.owner && (
                  <div>
                    <dt>GameObject</dt>
                    <dd>{objectLabel(object.owner)}</dd>
                  </div>
                )}
                {object.parent && (
                  <div>
                    <dt>Parent transform</dt>
                    <dd>{object.parent === '0' ? 'Root' : objectLabel(object.parent)}</dd>
                  </div>
                )}
                {object.fields.map(([key, value], index) => (
                  <div key={index}>
                    <dt>{key}</dt>
                    <dd>
                      <code>{value}</code>
                    </dd>
                  </div>
                ))}
              </dl>
            </details>
          </li>
        ))}
      </ul>
      <InspectionPager
        page={page}
        lastPage={Math.max(0, Math.ceil(data.objects.length / 15) - 1)}
        label="Unity objects"
        onChange={setPage}
      />
      {data.guids.length > 0 && (
        <details>
          <summary>
            Referenced GUIDs ({data.guids.length}
            {data.guids.length === 120 ? '+' : ''})
          </summary>
          <ul>
            {data.guids.map((guid) => (
              <li key={guid}>
                <Link to={'/assets?unity_guid=' + guid}>{guid}</Link>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

export function SourcePreview({
  source,
  truncated,
  unity,
}: {
  source: string;
  truncated: boolean;
  unity: boolean;
}) {
  const [page, setPage] = useState(0);
  const [showSource, setShowSource] = useState(!unity);
  const lines = useMemo(() => source.split(/\r?\n/), [source]);
  const visible = lines.slice(page * linePageSize, (page + 1) * linePageSize);
  return (
    <div>
      <div className="preview-controls">
        {unity && (
          <>
            <Button
              variant="secondary"
              aria-pressed={!showSource}
              onClick={() => setShowSource(false)}
            >
              Objects
            </Button>
            <Button
              variant="secondary"
              aria-pressed={showSource}
              onClick={() => setShowSource(true)}
            >
              Source
            </Button>
          </>
        )}
        <CopyValue label={truncated ? 'source excerpt' : 'source'} value={source} />
      </div>
      {truncated && (
        <p className="inspection-notice">
          Large file. Only the beginning is available for inspection and copying.
        </p>
      )}
      {showSource ? (
        <>
          {visible.some((line) => line.length > 16000) && (
            <p>Long lines are shortened on screen. Copy source to read the full available text.</p>
          )}
          <ol
            className="preview-source"
            aria-label="Read-only source"
            tabIndex={0}
            start={page * linePageSize + 1}
          >
            {visible.map((line, index) => (
              <li key={index}>
                <code>{highlight(line)}</code>
              </li>
            ))}
          </ol>
          <InspectionPager
            page={page}
            lastPage={Math.ceil(lines.length / linePageSize) - 1}
            label="Source lines"
            onChange={setPage}
          />
        </>
      ) : (
        <UnitySummary source={source} />
      )}
    </div>
  );
}
