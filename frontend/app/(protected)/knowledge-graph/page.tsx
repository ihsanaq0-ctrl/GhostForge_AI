'use client';

import React, { useEffect, useRef, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';
import * as d3 from 'd3';

interface GraphNode {
  id: string;
  name: string;
  entity_type: string;
  type?: string;
  group?: number;
}

interface GraphLink {
  source: string;
  target: string;
  relationship_type?: string;
}

interface EntityNode {
  entity_id?: string;
  id?: string;
  name: string;
  entity_type: string;
  [key: string]: unknown;
}

interface RelationshipRecord {
  relationship_id?: string;
  source_id: string;
  target_id: string;
  relationship_type?: string;
}

export default function KnowledgeGraphPage() {
  const [stats, setStats] = useState<Record<string, any>>({});
  const [entities, setEntities] = useState<GraphNode[]>([]);
  const [relationships, setRelationships] = useState<GraphLink[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedEntity, setSelectedEntity] = useState<GraphNode | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    Promise.all([
      api.get<Record<string, any>>('/api/v1/knowledge-graph/summary').catch(() => null),
      api.get<EntityNode[]>('/api/v1/knowledge-graph/entities?limit=100').catch(() => null),
      api.get<RelationshipRecord[]>('/api/v1/knowledge-graph/relationships?limit=200').catch(() => null),
    ]).then(([statsData, entitiesData, relData]) => {
      if (!statsData && !entitiesData) {
        setError('Unable to load knowledge graph data. Ensure the backend is running.');
      } else {
        if (statsData) setStats(statsData);
        if (entitiesData && Array.isArray(entitiesData)) {
          const nodes: GraphNode[] = entitiesData.map((e: EntityNode, i: number) => ({
            id: String(e.entity_id || e.id || i),
            name: e.name || e.entity_id || e.id || `Entity ${i}`,
            entity_type: String(e.entity_type || e.type || 'unknown'),
          }));
          setEntities(nodes);

          const nodeIds = new Set(nodes.map((n) => n.id));
          const links: GraphLink[] = Array.isArray(relData)
            ? relData
                .filter((r) => nodeIds.has(String(r.source_id)) && nodeIds.has(String(r.target_id)))
                .map((r) => ({
                  source: String(r.source_id),
                  target: String(r.target_id),
                  relationship_type: r.relationship_type || 'related_to',
                }))
            : [];
          setRelationships(links);
        }
      }
      setLoading(false);
    }).catch((err) => { setError(err.message || 'Failed to load knowledge graph'); setLoading(false); });
  }, []);

  // D3 force-directed graph
  useEffect(() => {
    if (!svgRef.current || entities.length === 0) return;

    const svg = d3.select(svgRef.current);
    const width = containerRef.current?.clientWidth || 800;
    const height = 500;

    svg.selectAll('*').remove();
    svg.attr('width', width).attr('height', height);

    // Define arrow marker for relationship edges
    svg.append('defs').append('marker')
      .attr('id', 'arrow')
      .attr('viewBox', '0 -5 10 10')
      .attr('refX', 20)
      .attr('refY', 0)
      .attr('markerWidth', 6)
      .attr('markerHeight', 6)
      .attr('orient', 'auto')
      .append('path')
      .attr('d', 'M0,-5L10,0L0,5')
      .attr('fill', '#c3c3d6');

    // Color scale by entity type
    const colorScale = d3.scaleOrdinal(d3.schemeCategory10);

    // Create the simulation
    const simulation = d3.forceSimulation(entities as d3.SimulationNodeDatum[])
      .force('link', d3.forceLink(relationships as d3.SimulationLinkDatum<d3.SimulationNodeDatum>[])
        .id((d: any) => d.id)
        .distance(100))
      .force('charge', d3.forceManyBody().strength(-200))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collision', d3.forceCollide(30));

    // Draw edges
    const link = svg.append('g')
      .selectAll('line')
      .data(relationships)
      .join('line')
      .attr('stroke', '#c3c3d6')
      .attr('stroke-width', 1.5)
      .attr('stroke-opacity', 0.6)
      .attr('marker-end', 'url(#arrow)');

    // Draw nodes
    const node = svg.append('g')
      .selectAll('g')
      .data(entities)
      .join('g')
      .style('cursor', 'pointer')
      .call(
        d3.drag<SVGGElement, GraphNode>()
          .on('start', (event, d) => {
            if (!event.active) simulation.alphaTarget(0.3).restart();
            (d as any).fx = (d as any).x ?? event.x;
            (d as any).fy = (d as any).y ?? event.y;
          })
          .on('drag', (event, d) => {
            (d as any).fx = event.x;
            (d as any).fy = event.y;
          })
          .on('end', (event, d) => {
            if (!event.active) simulation.alphaTarget(0);
            (d as any).fx = null;
            (d as any).fy = null;
          }) as any
      );

    // Node circles
    node.append('circle')
      .attr('r', 8)
      .attr('fill', (d) => colorScale(d.entity_type))
      .attr('stroke', '#fff')
      .attr('stroke-width', 2);

    // Node labels
    node.append('text')
      .text((d) => d.name.length > 16 ? d.name.slice(0, 14) + '…' : d.name)
      .attr('x', 12)
      .attr('y', 4)
      .attr('font-size', '11px')
      .attr('fill', '#3a3a53')
      .style('pointer-events', 'none');

    // Click handler
    node.on('click', (_event: any, d: GraphNode) => {
      setSelectedEntity(d);
    });

    // Tooltip on hover
    node.append('title').text((d) => `${d.name} (${d.entity_type})`);

    // Simulation tick
    simulation.on('tick', () => {
      link
        .attr('x1', (d: any) => d.source.x)
        .attr('y1', (d: any) => d.source.y)
        .attr('x2', (d: any) => d.target.x)
        .attr('y2', (d: any) => d.target.y);

      node.attr('transform', (d: any) => `translate(${d.x},${d.y})`);
    });

    return () => { simulation.stop(); };
  }, [entities, relationships]);

  // Group entities by type for the breakdown
  const typeCounts: Record<string, number> = {};
  entities.forEach((e) => {
    const t = e.entity_type || 'unknown';
    typeCounts[t] = (typeCounts[t] || 0) + 1;
  });
  const typesList = Object.entries(typeCounts).sort((a, b) => b[1] - a[1]);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Knowledge Graph</h1>
        <p className="text-cyberdark-500 mt-1">Entity relationship visualization and graph-based analysis</p>
      </div>

      {loading ? (
        <div className="grid gap-6 md:grid-cols-3">
          {Array.from({length: 3}).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <p className="text-lg font-medium text-red-800">Connection Error</p>
          <p className="mt-1 text-sm text-red-600">{error}</p>
          <button
            onClick={() => window.location.reload()}
            className="mt-4 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            Retry
          </button>
        </div>
      ) : (
        <>
          <div className="grid gap-6 md:grid-cols-3">
            <Card elevated>
              <CardContent className="text-center">
                <p className="text-3xl font-bold text-cyberdark-900">{stats.total_entities ?? entities.length}</p>
                <p className="text-sm text-cyberdark-500">Entities</p>
              </CardContent>
            </Card>
            <Card elevated>
              <CardContent className="text-center">
                <p className="text-3xl font-bold text-cyberdark-900">{stats.total_relationships ?? relationships.length}</p>
                <p className="text-sm text-cyberdark-500">Relationships</p>
              </CardContent>
            </Card>
            <Card elevated>
              <CardContent className="text-center">
                <p className="text-3xl font-bold text-cyberdark-900">{typesList.length}</p>
                <p className="text-sm text-cyberdark-500">Entity Types</p>
              </CardContent>
            </Card>
          </div>

          {/* D3 Force-Directed Graph */}
          {entities.length > 0 && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-cyberdark-900">Graph Visualization</h2>
                  <span className="text-xs text-cyberdark-400">{entities.length} nodes · {relationships.length} edges · Drag to explore</span>
                </div>
              </CardHeader>
              <CardContent>
                <div ref={containerRef} className="w-full overflow-hidden rounded-lg border border-cyberdark-200 bg-cyberdark-50/50">
                  <svg ref={svgRef} className="w-full" style={{ minHeight: '500px' }} />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Selected entity detail */}
          {selectedEntity && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-cyberdark-900">{selectedEntity.name}</h2>
                  <button onClick={() => setSelectedEntity(null)} className="text-cyberdark-400 hover:text-cyberdark-600">&times;</button>
                </div>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-cyberdark-400">ID</span>
                    <p className="font-medium text-cyberdark-700">{selectedEntity.id}</p>
                  </div>
                  <div>
                    <span className="text-cyberdark-400">Type</span>
                    <p className="font-medium text-cyberdark-700">
                      <Badge variant="info" size="sm">{selectedEntity.entity_type}</Badge>
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Entity types breakdown */}
          {typesList.length > 0 && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold text-cyberdark-900">Entity Types</h2>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {typesList.map(([type, count]) => (
                    <div key={type} className="flex items-center justify-between text-sm">
                      <span className="text-cyberdark-700">{type.replace(/_/g, ' ')}</span>
                      <Badge variant="default" size="sm">{count}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
