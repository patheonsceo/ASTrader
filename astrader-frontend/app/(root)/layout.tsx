import Header from "@/components/Header";
import { createClient } from "@/lib/supabase/server";
import { redirect } from "next/navigation";

const Layout = async ({ children }: { children : React.ReactNode }) => {
    const supabase = await createClient();
    const { data: { user } } = await supabase.auth.getUser();

    // TEMPORARY: Use mock user for testing with placeholder Supabase credentials
    // TODO: Uncomment the redirect once real Supabase credentials are configured
    // if (!user) redirect('/sign-in');

    const userData = user ? {
        id: user.id,
        name: user.user_metadata?.full_name || user.email?.split('@')[0] || 'User',
        email: user.email || '',
    } : {
        id: 'test-user',
        name: 'Test User',
        email: 'test@example.com',
    }

    return (
        <main className="min-h-screen text-gray-400">
            <Header user={userData} />

            <div className="container py-10">
                {children}
            </div>
        </main>
    )
}
export default Layout
