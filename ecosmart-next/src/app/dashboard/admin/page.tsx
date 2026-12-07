import { redirect } from "next/navigation";
import { dashboardPathForRole, getSessionUser } from "@/lib/auth";
import AdminDashboardClient from "@/components/dashboards/AdminDashboardClient";

export const dynamic = "force-dynamic";

export default async function AdminDashboardPage() {
  const user = await getSessionUser();
  if (!user) redirect("/login");
  if (user.role !== "admin") redirect(dashboardPathForRole(user.role));
  return <AdminDashboardClient user={user} />;
}
