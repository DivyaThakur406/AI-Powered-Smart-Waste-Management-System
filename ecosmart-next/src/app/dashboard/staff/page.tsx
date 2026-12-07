import { redirect } from "next/navigation";
import { dashboardPathForRole, getSessionUser } from "@/lib/auth";
import StaffDashboardClient from "@/components/dashboards/StaffDashboardClient";

export const dynamic = "force-dynamic";

export default async function StaffDashboardPage() {
  const user = await getSessionUser();
  if (!user) redirect("/login");
  if (user.role !== "staff") redirect(dashboardPathForRole(user.role));
  return <StaffDashboardClient user={user} />;
}
