import { redirect } from "next/navigation";
import { dashboardPathForRole, getSessionUser } from "@/lib/auth";
import CitizenDashboardClient from "@/components/dashboards/CitizenDashboardClient";

export const dynamic = "force-dynamic";

export default async function CitizenDashboardPage() {
  const user = await getSessionUser();
  if (!user) redirect("/login");
  if (user.role !== "citizen") redirect(dashboardPathForRole(user.role));
  return <CitizenDashboardClient user={user} />;
}
