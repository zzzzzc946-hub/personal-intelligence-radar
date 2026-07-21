import {
  BookOpen,
  CircleDollarSign,
  FolderOpen,
  History,
  ListChecks,
  Radar,
  Settings,
} from "lucide-react";
import { NavLink } from "react-router-dom";

const items = [
  { to: "/", label: "今日雷达", icon: Radar, end: true },
  { to: "/timeline", label: "时间线", icon: History },
  { to: "/materials", label: "素材池", icon: FolderOpen },
  { to: "/knowledge", label: "知识库", icon: BookOpen },
  { to: "/providers", label: "来源与费用", icon: CircleDollarSign },
  { to: "/operations", label: "任务", icon: ListChecks },
  { to: "/settings", label: "设置", icon: Settings },
];

export function AppNav() {
  return (
    <nav className="app-nav" aria-label="工作台导航">
      {items.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} title={label}>
          <Icon aria-hidden="true" size={18} />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
