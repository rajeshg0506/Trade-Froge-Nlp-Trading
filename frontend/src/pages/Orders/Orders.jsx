import { useEffect, useState } from "react";
import "./Orders.css";

export default function Orders(){

const [orders,setOrders]=useState([]);

useEffect(()=>{

const data=localStorage.getItem("orders");

if(data){

setOrders(JSON.parse(data));

}

},[]);

return(

<div className="orders-page">

<h1>Order Book</h1>

<table>

<thead>

<tr>

<th>Time</th>

<th>Symbol</th>

<th>Side</th>

<th>Qty</th>

<th>Status</th>

</tr>

</thead>

<tbody>

{orders.map((o,index)=>(

<tr key={index}>

<td>{o.time}</td>

<td>{o.symbol}</td>

<td>{o.side}</td>

<td>{o.quantity}</td>

<td>{o.status}</td>

</tr>

))}

</tbody>

</table>

</div>

);

}