import './globals.css'
export const metadata={title:'Учимся с Масей · 5 класс',description:'Школьная библиотека и занятия с Масей',icons:{icon:'/favicon.svg'}}
export default function RootLayout({children}:{children:React.ReactNode}) {
 return <html lang="ru"><body>{children}</body></html>
}
