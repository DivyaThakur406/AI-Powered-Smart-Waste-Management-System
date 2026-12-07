"use client";

import { useEffect } from "react";
import { MapContainer, TileLayer, CircleMarker, Marker, Popup, Polyline, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import type { BinRecord, PickupRecord } from "@/lib/db";

interface WasteMapProps {
  bins: BinRecord[];
  polyline?: [number, number][];
  pickups?: PickupRecord[];
  selectedPin?: [number, number] | null;
  onSelectPin?: (lat: number, lng: number) => void;
  heightClass?: string;
}

function FitBoundsHelper({ bins, pickups }: { bins: BinRecord[]; pickups?: PickupRecord[] }) {
  const map = useMap();
  useEffect(() => {
    const pts: [number, number][] = [
      ...bins.map((b) => [b.latitude, b.longitude] as [number, number]),
      ...(pickups || [])
        .filter((p) => p.latitude != null && p.longitude != null)
        .map((p) => [p.latitude, p.longitude] as [number, number]),
    ];
    if (pts.length > 0) {
      map.fitBounds(pts, { padding: [32, 32], maxZoom: 13 });
    }
  }, [bins, pickups, map]);
  return null;
}

function MapClickPicker({ onSelectPin }: { onSelectPin?: (lat: number, lng: number) => void }) {
  useMapEvents({
    click(e) {
      if (onSelectPin) {
        onSelectPin(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5)));
      }
    },
  });
  return null;
}

function getBinColor(fillLevel: number): string {
  if (fillLevel >= 75) return "#ef4444";
  if (fillLevel >= 60) return "#f59e0b";
  return "#10b981";
}

const pinIcon = L.divIcon({
  className: "custom-pickup-pin",
  html: `<div style="width:18px;height:18px;border-radius:9999px;background:#3b82f6;border:3px solid #ffffff;box-shadow:0 2px 8px rgba(0,0,0,0.45);"></div>`,
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

export default function WasteMap({
  bins,
  polyline = [],
  pickups = [],
  selectedPin,
  onSelectPin,
  heightClass = "h-[360px]",
}: WasteMapProps) {
  const defaultCenter: [number, number] =
    selectedPin || (bins.length > 0 ? [bins[0].latitude, bins[0].longitude] : [12.9716, 77.5946]);

  return (
    <div className={`${heightClass} w-full rounded-xl overflow-hidden border border-slate-800`}>
      <MapContainer center={defaultCenter} zoom={12} scrollWheelZoom={true} className="h-full w-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {!selectedPin && <FitBoundsHelper bins={bins} pickups={pickups} />}
        <MapClickPicker onSelectPin={onSelectPin} />

        {polyline.length >= 2 && (
          <Polyline
            positions={polyline}
            pathOptions={{ color: "#f97316", weight: 4, dashArray: "8 6", opacity: 0.9 }}
          />
        )}

        {selectedPin && (
          <Marker position={selectedPin} icon={pinIcon}>
            <Popup>
              <div className="text-slate-900 text-xs font-semibold">
                Selected Pickup Pin<br />
                {selectedPin[0]}, {selectedPin[1]}
              </div>
            </Popup>
          </Marker>
        )}

        {pickups
          .filter((p) => p.latitude != null && p.longitude != null)
          .map((p) => (
            <CircleMarker
              key={`pickup-${p.id}`}
              center={[p.latitude, p.longitude]}
              radius={9}
              pathOptions={{ color: "#ffffff", weight: 2, fillColor: "#3b82f6", fillOpacity: 0.9 }}
            >
              <Popup>
                <div className="text-slate-900 text-xs space-y-1 min-w-[170px]">
                  <div className="font-bold">Pickup: {p.item_name}</div>
                  <div>{p.address}</div>
                  <div>Status: <strong>{p.status}</strong></div>
                </div>
              </Popup>
            </CircleMarker>
          ))}

        {bins.map((bin) => {
          const color = getBinColor(bin.fill_level);
          return (
            <CircleMarker
              key={bin.id}
              center={[bin.latitude, bin.longitude]}
              radius={bin.fill_level >= 75 ? 11 : 8}
              pathOptions={{ color: "#ffffff", weight: 1.5, fillColor: color, fillOpacity: 0.88 }}
            >
              <Popup>
                <div className="text-slate-900 min-w-[190px] text-xs space-y-1">
                  <div className="font-bold text-sm">{bin.name}</div>
                  <div className="text-slate-600">{bin.bin_code} &bull; {bin.ward}</div>
                  <div className="flex justify-between pt-1 border-t border-slate-200">
                    <span>Category:</span>
                    <strong>{bin.category}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Fill Level:</span>
                    <strong style={{ color }}>{bin.fill_level}%</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Battery / Temp:</span>
                    <strong>{bin.battery_pct}% &bull; {bin.temperature_c}&deg;C</strong>
                  </div>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}
