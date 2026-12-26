/*
تعليمات لأي نموذج ذكاء اصطناعي (متعدلش index.jsx):
- أي تصميم (designs/name.jsx) أو أداة (tools/Name.jsx) تعملها، لازم يبقى فيها
  export const preview = {...} فيه كل حاجة ينفع أعدلها من Props
  (الألوان، أحجام الخط، النصوص الثابتة، الأبعاد)، ومتكتبهاش ثابتة جوه الكود.
- اسم الـ component في الأداة = اسم الملف.
- كل لون اسمه فيه كلمة color.
- التصميم export default، ومعاه json/name.json فيه "design": "name"
- شكل الـ json: {title, design, scenes: [{scene, title, steps: [{narration}]}]}
*/

import {AbsoluteFill, Audio, Composition, Sequence, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
// tools/visuals.jsx اختياري: لو موجود بيرسم الرسومات، ولو لأ التصاميم بتعرض الكلام بس
const found = require.context('./tools', true, /visuals\.jsx$/);
const {Stage, stabilize} = found.keys().length ? found(found.keys()[0]) : {};

// أي أداة في tools فيها export اسمه preview بتظهر لوحدها في الـ Studio
// لازم اسم الـ component يبقى نفس اسم الملف
const toolFiles = require.context('./tools', true, /\.jsx$/);
const TOOLS = toolFiles.keys().map((k) => {
  const m = toolFiles(k);
  const name = k.replace(/^.*\/|\.jsx$/g, '');
  return {name, Tool: m[name] ?? m.default, preview: m.preview};
}).filter((t) => t.Tool && t.preview);

const ToolPage = ({tool, ...props}) => {
  const {Tool} = TOOLS.find((t) => t.name === tool);
  return (
    <AbsoluteFill style={{background: '#fff', padding: 80}}>
      <Tool {...props} />
    </AbsoluteFill>
  );
};

const FPS = 30;
const f = (s) => Math.round(s * FPS);

// كل ملف json في المجلدين بيتقري لوحده: lectures/W02.json معاه timing/W02.json
const load = (ctx) => Object.fromEntries(ctx.keys().map((k) => [k.replace(/^\.\/|\.json$/g, ''), ctx(k)]));
// أي ملف jsx في designs بيبقى تصميم، واسمه هو اسم الملف
const DESIGNS = Object.fromEntries(Object.entries(load(require.context('./designs', true, /\.jsx$/)))
  .map(([file, m]) => [file.replace(/^.*\/|\.jsx$/g, ''), m.default]));
// أي تصميم فيه export اسمه preview قيمه بتظهر في Props
const designFiles = require.context('./designs', true, /\.jsx$/);
const SETTINGS = Object.fromEntries(designFiles.keys().map((k) => [k.replace(/^.*\/|\.jsx$/g, ''), designFiles(k).preview]));
// الريلز والمونتاج تصاميم خاصة: مش بتاخد الرسمة الجاهزة
const isSpecial = (name) => name.endsWith('reel') || name === 'montage';

// المحاضرة تختار تصميمها بـ design أو reel أو montage، ولو مختارتش تطلع بكل التصاميم العادية
const designsFor = (l) => {
  const wanted = l.design ?? (l.reel ? (DESIGNS[`${l.reel}reel`] ? `${l.reel}reel` : 'reel') : l.montage ? 'montage' : null);
  if (!wanted) return Object.keys(DESIGNS).filter((n) => !isSpecial(n));
  return DESIGNS[wanted] ? [wanted] : [];
};

// json/NAME.json فيه النص، و timing/NAME.json فيه التوقيت
const lectures = load(require.context('./json', false, /\.json$/));
const timings = load(require.context('./timing', false, /\.json$/));

// قبل ما الصوت يتولد: توقيت تقريبي من طول الكلام عشان تشوف الشكل
const estimate = (data) => {
  const steps = data.scenes.flatMap((sc) => sc.steps.map((st, i) => ({id: [sc.scene, i], len: Math.max(2, st.narration.length / 13)})));
  let t = 0;
  const starts = steps.map((s) => (t += s.len) - s.len);
  return [{file: null, duration: t, starts, steps: steps.map((s) => s.id)}];
};

Object.values(lectures).forEach((l) => l.scenes.forEach((sc) => stabilize?.(sc)));

const partsOf = (id) => timings[id] ?? estimate(lectures[id]);

// Remotion بيقبل حروف إنجليزي وأرقام و - بس، فبنحول أي حرف تاني. اسم ملفك زي ما هو
const safeId = (s) => s.replace(/[^a-zA-Z0-9-]/gu, (c) => `-${c.codePointAt(0).toString(16)}-`);

const listOf = (step) => step.visuals ?? [step.visual];

const Review = ({id, design, ...settings}) => {
  const Design = DESIGNS[design];
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const data = lectures[id];
  let from = 0;
  let before = [];
  let lastTitle = '';
  return (
    <AbsoluteFill style={{background: '#000'}}>
      {partsOf(id).map((t, p) => {
        const start = from;
        from += f(t.duration);
        return (
          <Sequence key={p} from={start} durationInFrames={f(t.duration)}>
            {t.file && <Audio src={staticFile(t.file)} />}
            {t.steps.map(([n, k], i) => {
              const scene = data.scenes.find((s) => s.scene === n);
              const step = scene?.steps[k];
              if (!step) throw new Error(`timing قديم: شغل python timing.py ${id} تاني`);
              const prior = before;
              const newTitle = scene.title !== lastTitle;
              before = listOf(step);
              const history = scene.steps.slice(0, k + 1).map((x) => x.narration);
              lastTitle = scene.title;
              const a = f(t.starts[i]);
              const b = f(t.starts[i + 1] ?? t.duration);
              return (
                <Sequence key={i} from={a} durationInFrames={Math.max(1, b - a)}>
                  <Design {...settings} title={scene.title} step={step} newTitle={newTitle} history={history} badge={data.title}
                    sceneNo={data.scenes.indexOf(scene) + 1} sceneCount={data.scenes.length}
                    before={prior[0]}
                    stage={isSpecial(design) || !Stage ? null : <Stage now={listOf(step)} before={prior} />} />
                </Sequence>
              );
            })}
          </Sequence>
        );
      })}
      {!timings[id] && <div style={{position: 'absolute', top: 16, right: 24, color: '#f87171', fontSize: 30, fontFamily: 'sans-serif'}}>PREVIEW: NO AUDIO</div>}
      <div style={{position: 'absolute', bottom: 0, left: 0, height: 10, background: '#38bdf8', width: `${interpolate(frame, [0, durationInFrames], [0, 100])}%`}} />
    </AbsoluteFill>
  );
};

registerRoot(() => (
  <>
    {TOOLS.map((t) => (
      <Composition key={t.name} id={`tool-${t.name.replace(/[^a-zA-Z0-9-]/g, '-')}`} component={ToolPage} defaultProps={{tool: t.name, ...t.preview}} width={1920} height={1080} fps={FPS} durationInFrames={90} />
    ))}
    {Object.keys(lectures).flatMap((id) => designsFor(lectures[id]).map((design) => {
      const name = design === 'classic' ? id : `${id}-${design}`;
      return (
        <Composition key={name} id={safeId(name)} component={Review} defaultProps={{id, design, ...(typeof SETTINGS[design] === 'function' ? SETTINGS[design](lectures[id]) : SETTINGS[design])}} width={design.endsWith('reel') ? 1080 : 1920} height={design.endsWith('reel') ? 1920 : 1080} fps={FPS}
          durationInFrames={Math.max(1, partsOf(id).reduce((n, t) => n + f(t.duration), 0))} />
      );
    }))}
  </>
));