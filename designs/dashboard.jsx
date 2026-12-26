import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Table} from '../tools/Table';

// القيم اللي تقدر تغيرها من Props
// عدد خانات الألوان بيتحسب لوحده من ملف الـ JSON
const PALETTE = ['#dc2626', '#16a34a', '#4b45c6', '#d97706'];
export const preview = (data) => {
  const all = data.scenes.flatMap((sc) => sc.steps.map((st) => st.tables ?? []));
  const count = Math.max(0, ...all.map((t) => t.length));
  return {tableColors: Array.from({length: count}, (_, i) =>
    all.find((t) => t[i]?.color)?.[i].color ?? PALETTE[i % PALETTE.length])};
};

const card = {background: '#1e293b', borderRadius: 24, padding: 40, boxSizing: 'border-box'};

export default function Dashboard({title, step, badge, sceneNo, sceneCount, stage, tableColors}) {
  const opacity = interpolate(useCurrentFrame(), [0, 12], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{background: '#0f172a', color: '#eef', fontFamily: 'sans-serif', direction: 'rtl', padding: 60, gap: 32}}>
      <div style={{display: 'flex', justifyContent: 'space-between', fontSize: 30, color: '#38bdf8'}}>
        <span>{badge}</span>
        <span>{sceneNo} / {sceneCount}</span>
      </div>
      <div style={{fontSize: 60, fontWeight: 'bold'}}>{title}</div>
      {stage && <div style={{...card, flex: 1, position: 'relative', overflow: 'hidden', direction: 'ltr'}}>{stage}</div>}
      <div style={{...card, fontSize: 44, lineHeight: 1.7, opacity, flex: stage ? 'none' : 1}}>{step.narration}</div>
      <div style={{display: 'flex', gap: 32, direction: 'ltr'}}>
        {(step.tables ?? []).map((t, i) => (
          <div key={i} style={{...card, flex: 1}}>
            <Table head={t.head} rows={t.rows} color={tableColors[i % tableColors.length]} />
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
}