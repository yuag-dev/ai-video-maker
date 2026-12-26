import React from 'react';

// مثال لأداة: <Table head={['A', 'B']} rows={[[1, 2]]} color="#4b45c6" />
export const Table = ({head, rows, color = '#4b45c6', size = 30}) => (
  <table style={{width: '100%', borderCollapse: 'collapse', fontSize: size, textAlign: 'center'}}>
    <thead>
      <tr>{head.map((h, i) => <th key={i} style={{background: color, color: '#fff', padding: 14}}>{h}</th>)}</tr>
    </thead>
    <tbody>
      {rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} style={{border: `2px solid ${color}55`, padding: 14}}>{c}</td>)}</tr>)}
    </tbody>
  </table>
);