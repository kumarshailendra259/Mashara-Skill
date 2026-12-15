
## 2026-12-15 — Frontend: no self-recursive JSX components
`babel-loader` in this CRA/craco setup throws `RangeError: Maximum call stack size exceeded`
for any component that renders itself (tree views). Flatten the tree into rows with an
iterative stack + an `expanded` Set instead (see `components/hrms/OrgChartTab.jsx`).
