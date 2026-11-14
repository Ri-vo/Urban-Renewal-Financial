import { BuildingViewer } from './BuildingViewer';
import type { BuildingAsset } from './model';
import metadata from './assets/metadata.json';
// Inlined only in this lazy chunk; works with the existing /assets/*.js server.
import modelUrl from './assets/duplex.glb?url&inline';

const sample: BuildingAsset = {
  id: metadata.id,
  title: metadata.title,
  url: modelUrl,
  floors: metadata.storeys.filter(row => /^Level [12]$/.test(row.name)).map((row, index) => ({
    id: row.id, label: `${index + 1}층`, cutHeight: row.elevation + 1.2,
  })),
  attribution: 'BSI (2020) “Duplex Apartment Test Files,” buildingSMART International',
  sourceUrl: 'https://github.com/buildingSMART-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Duplex%20Apartment',
};

export default function SampleViewer() { return <BuildingViewer asset={sample} />; }
