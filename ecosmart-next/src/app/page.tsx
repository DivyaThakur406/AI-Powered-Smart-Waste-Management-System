import { redirect } from "next/navigation";
import { dashboardPathForRole, getSessionUser } from "@/lib/auth";

export const dynamic = "force-dynamic";

export default async function HomeRedirectPage() {
  const user = await getSessionUser();
  if (!user) {
    redirect("/login");
  }
  redirect(dashboardPathForRole(user.role));
}
