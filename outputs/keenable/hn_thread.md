id: fch_sector-avens-read-ail-spot-tail-sped-mapper-buzz-lag (this call's id; each result shows its own id in [brackets]: this id, a dot and its rank)

Title: My YC app: Dropbox - Throw away your USB drive
URL: https://news.ycombinator.com/item?id=8863
Published: 2007-04-04
Truncated: showing the first 19997 of 29437 characters. Raise max_chars to get more.

# [My YC app: Dropbox - Throw away your USB drive](http://www.getdropbox.com/u/2/screencast.html) (getdropbox.com)

104 points on [Apr 4, 2007](https://news.ycombinator.com/item?id=8863) | 71 comments

## Comments

[Apr 5, 2007](https://news.ycombinator.com/item?id=9224)

I have a few qualms with this app:

1. For a Linux user, you can already build such a system yourself quite trivially by getting an FTP account, mounting it locally with curlftpfs, and then using SVN or CVS on the mounted filesystem. From Windows or Mac, this FTP account could be accessed through built-in software.

2. It doesn't actually replace a USB drive. Most people I know e-mail files to themselves or host them somewhere online to be able to perform presentations, but they still carry a USB drive in case there are connectivity problems. This does not solve the connectivity issue.

3. It does not seem very "viral" or income-generating. I know this is premature at this point, but without charging users for the service, is it reasonable to expect to make money off of this?

[Apr 5, 2007](https://news.ycombinator.com/item?id=9272)

1. re: the first part, many people want something plug and play. and even if they were plug and play, the problem is that the user experience (on windows at least) with online drives generally sucks, and you don't have disconnected access.

windows for sure doesn't hide latency well (CIFS is bad, webdav etc. are worse), and most apps are written as if the disk was local, and assume, for example, accessing a file only takes a few ms. if the server is 80ms away, and you do 100 accesses (e.g. the open file common dialog listing a directory and poking files for various attributes or icons) serially, suddenly your UI locks up for _seconds_ (joel spolsky summarizes this well in his article on leaky abstractions.) ditto saving any file; you change one character in your 20mb word file and hit save, and your upstream-capped 40k/sec comcast connection is hosed for 8 minutes. sure for docs of a few hundred k it's fine, but doing work on large docs on an online drive feels like walking around with cinder blocks tied to your feet. anyway, the point of that rant was that dropbox uses a _local_ folder with efficient sync in the background, which is an important difference :)

2. true, if you're both not at your computer and on another computer without net access, this won't replace a usb drive :) but the case i'm worried about is being, for example, on a plane, and dropbox will let you get to the most recent version of your docs at the time you were last connected, and will sync everything up when you get back online (without you having to copy anything or really do anything.)

3. there are some unannounced viral parts i didn't get to show in there :) it'll be a freemium model. up to x gb free, tiered plans above that.

[Apr 6, 2007](https://news.ycombinator.com/item?id=9479)

You are correct that this presents a very good, easy-to-install piece of functionality for Windows users. The Windows shortcomings that you point out are certainly problems, and I think that your software does a good job of overcoming that.

The part about efficient background sync is a good point, too. I have noticed some minor lagging using curlftpfs in Linux, and that might be something that would make for a better solution in the Linux world, so thanks for that idea.

Your use-case described in #2 does make sense, but I still agree with others' comments here that claiming that it replaces USB drives is a bad idea in general. All of your feedback was well-thought-out and appreciated; I only hope that I was able to give you a sneak preview of some of the potential criticisms you may receive. Best of luck to you!

[Apr 4, 2007](https://news.ycombinator.com/item?id=8917)

This is genius. It's is problem everyone is having, and everyone knew it ([http://www.aaronsw.com/weblog/lazybackup](http://www.aaronsw.com/weblog/lazybackup) ). If it really works as well as it looks in that demo then they nailed it. I'm both envious and inspired. I'll be surprised if YC does not fund them.

[Apr 4, 2007](https://news.ycombinator.com/item?id=8884)

Drew,

I saw your short demo at BarCamp and I must say Dropbox looks great! Are you planning on having a Linux port as well, or is too early to talk about that?

Also, as another SFP applicant I have to tell you that I really hope you get the funding - you deserve it.

[Apr 4, 2007](https://news.ycombinator.com/item?id=8892)

thanks :)

a linux port is doable (mac will come first) -- everything's written in python and was designed from the outset to be portable. although this isn't the initial focus of dropbox, a linux port would be interesting for maintaining small web sites or web apps -- instead of using scp/sftp or equivalent you could just modify the files on your desktop and have them synced to your web host.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9081)

Hey Drew,

Congrats on a great product. A linux port would be great for servers - I'm always rsyncing stuff between my linux boxes.

For those who don't have shell access though, it would be cool if you integrated the service with (S)FTP. I don't even think you'd need to sync to the server.

Just giving the user the ability push his/her dropbox public folder to a server using (S)FTP would give your software several new use cases.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9151)

+1 on being able to specify a folder inside the dropbox as a "server" folder, which means it has it's own ftp address, user, and password settings. Anything dragged there is automatically synched with that account. I thought of this as well as soon as I read that post about Linux support, as this would work with shared hosting without expecting hosts to install dropbox on their linux boxes. And the data would be backed up as well automatically in a third place (the drop box.) And, you'd have access to retrieve an older version of a file. This basically replaces the need for FTP clients if you also add a way to chmod the folders inside the "server" folder. Sam is 100% right.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9073)

All written in Python? I'd love to know a bit more about what you're doing if you can share. I put together a similar tool last year for myself (Windows-only) using NTFS' USN journal, but it sounds like you're doing something different.

The app looks great.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9083)

yup; i'd be happy to talk offline about it; shoot me an email at drew@getdropbox.com .

[Apr 5, 2007](https://news.ycombinator.com/item?id=9024)

You might want to check out FUSE for Linux. There are various programs built on top of it which allow remote filesystems to look exactly like local ones. Two that I use are curlftpfs and sshfs. It's really nice to be able to perform any of my computer's programs on these remote files, and it looks very similar to what Dropbox accomplishes. Of course, you would need to have an FTP or SSH login somewhere, but you can get free FTP access from e.g. Lycos, so that shouldn't be an issue.

In short, I guess I'm curious what separates Dropbox from using a free FTP service which is connected either through Windows' built-in Network Places or Linux's curlftpfs. There are obvious differences, but are they enough to warrant fees?

[Apr 4, 2007](https://news.ycombinator.com/item?id=8888)

I second that notion. I'm very impressed at how clean and easy you made it. What kind of a response have you gotten?

[Apr 4, 2007](https://news.ycombinator.com/item?id=8887)

It's pretty nice, and I was thinking to myself - hey cool, I could make an online backup of my code. Then it occured to me - who the hell is this guy, and why should I trust my code to be on his server!?

That's a huge issue you should consider. Why would people feel comfortable leaving their valuable stuff on "Drews" server?

[Apr 4, 2007](https://news.ycombinator.com/item?id=8889)

data's stored on s3, and encrypted before storage -- there'll be another option to enter in an additional passphrase (or private key) when installing in order to encrypt your data before it leaves your computer (kind of like what mozy does.)

[Apr 6, 2007](https://news.ycombinator.com/item?id=9707)

Maybe, but the encryption is entirely in the hands of the client application that dropbox provides (I suppose it is not open source), so it is still a matter of faith.

[Apr 4, 2007](https://news.ycombinator.com/item?id=8952)

The only problem is that you have to install something. See, it's not the same as USB drive. Most corporate laptops are locked and you can't install anything on them. That's gonna be the problem. Also, another point where your USB comparison fails is that USB works in places where you don't have internet access.

My suggestion is to drop the "Throw away your USB drive" tag line and use something else... it will just muddy your vision.

Kudos for launching it!!! Launching/shipping is extremely hard and you pulled it off! Super!

[Apr 5, 2007](https://news.ycombinator.com/item?id=9153)

What about this on the download page (also good for a press release.)

Drop Box: Automatically safeguards even your biggest worries, so you don't have any!

What is a Drop Box?

Your Drop Box is a File Cabinet that Follows You Around Everywhere You Want to Go, Across Your Computers, or Across The Country.

Download and start using it today. (link goes here.)

Your Drop Box includes your own Secretary who Files and Photocopies Every Document You Make or Edit, So You Can See What Each Document Looked Like Yesterday, Two Days Ago, or at Any Point In Time. Did I Mention the Secretary and the File Cabinet are Fire-Proof and Wireless?

But, it's all digital. And, it's secure. And it's built to work between as many Windows desktops or laptop computer you use at NO EXTRA COST! See for yourself! (another link to the download.)

Or, access your files at work from a web-based interface! It's so flexible!

Q: Do I have to change how I work?

A: Absolutely not. Any file and folder (Word documents, spreadsheets, family photos, etc) you add to your Drop Box folder is automatically synchronized and saved remotely.

Q: What is the Drop Box folder?

A: It's just a special folder which will appear on your computer. Anything added to it is automatically saved, synchronized, and "dated" so you can go back in time!

Try it now! (another download link) It's safe, it's free, and you can use it on as many computers to share, backup, and keep archived file versions on, as you need to, by registering for just one account!

[Apr 5, 2007](https://news.ycombinator.com/item?id=9235)

"Your Drop Box is a File Cabinet that Follows You Around Everywhere You Want to Go, Across Your Computers, or Across The Country."

Ladies & Gentlemen, the WORLD'S LIGHTEST FILE CABINET. Great for cross-country roadtrips! =)

[Apr 4, 2007](https://news.ycombinator.com/item?id=8869)

This has great potential!

Only suggestion I would have is go slower on the demo. I know you lost me very early into it switching between windows.

If you are looking for a wider audience than those who already know the context of dropbox, make a video where you lay out the case for use of dropbox using simple examples from user point of view(think a college student) and then in the demo show just the basic features. I got the feeling you tried to show too many features too quickly.

In general, I have realized it is much better to launch with something that does a few things REALLY well rather than a lot of things with little focus. When you launch with whole lot of features people assume you are competing with the big companies. When you launch small and do it well, it is easier to attract a user-base and THEN keep feeding it more advance features in form of updates.

Good luck! Looks slick from the UI.

[Apr 4, 2007](https://news.ycombinator.com/item?id=8949)

Looks like a great product, and I will second the parent comment.

One thing they teach at YC, and in one of pg's essays ([http://www.paulgraham.com/investors.html),](http://www.paulgraham.com/investors.html),) is to present a story instead of a list of features. That way you answer the question of "Why would I use this product?" simultaneously to answering "What does this product do?".

[Apr 4, 2007](https://news.ycombinator.com/item?id=8960)

I love that approach (my weblog is called "Story-Driven" after all) because it automatically breaks technical people out of a taxonomic, procedural mindset. So many descriptions of things are on the order of "well, it's a set of pliers with a light on it" instead of "it's how I change fuses in my rusty fusebox in the middle of the night."

You can't emphasize enough to people to tell a story, and the screencast is a great crucible for whether you have a good story to tell. Screencasts aren't appreciated enough for the way they've helped people understand concepts that are a little more technical than they normally would sit still for.

[Apr 4, 2007](https://news.ycombinator.com/item?id=8873)

Cool stuff indeed. I would give 5 stars for such an useful application. I dont know if users can have administrative rights installing this features on some random computers, cant u incorporate something like web based interface?

[Apr 4, 2007](https://news.ycombinator.com/item?id=8875)

it should degrade gracefully and work without admin rights; in addition you can download (and soon, upload) via the web interface if you're not at one of your computers.

[Apr 4, 2007](https://news.ycombinator.com/item?id=8877)

Then u would win this YC for sure as i can see potential in this. Good luck mate :)

[Apr 4, 2007](https://news.ycombinator.com/item?id=8958)

How are you going to scale up your storage to meet the demands of the users? Are you doing something clever, like Google Filesystem? This is not an easy problem, if you aren't prepared for it in advance. If 10,000 users sign up tomorrow... you might be very very hosed, as opposed to very very happy.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9132)

The linked computers can be used for a kind of distributed storage system (like GFS). Say each user shares an amount of storage resources and can use a specific amount of storage of the system. If the users are willing to accept such a deal, you can reduce the cost of your own storage resources. A major problem of course is the reliability of the system.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9217)

There's a recent research project called Farsite which tries to answer these questions.

[http://research.microsoft.com/~adya/pubs/osdi2002.pdf](http://research.microsoft.com/~adya/pubs/osdi2002.pdf)

[Apr 4, 2007](https://news.ycombinator.com/item?id=8969)

Amazon S3

[Apr 5, 2007](https://news.ycombinator.com/item?id=9001)

Look at the prices for S3:

* $0.15 per GB-Month of storage used.* $0.20 per GB of data transferred.

So, that means Dropbox is going to have to resell S3 at a premium for the added value of these nice Coda-like features. Would you pay a premium for these Dropbox features? Maybe, I don't know.

Also, what's the typical use case? How much bandwidth/storage are people going to consume? Because, if I store 100 megabytes... my bill will pennies every month (going on S3 prices). You cannot transact pennies per user per month. If you could, then you've cracked the micropayments problem wide open. Maybe there would be a base fee? Like $5/month or something. Would people pay that much for online storage?

I don't know how other revenue generation models can be applied. Advertising? Selling a user's data to other businesses? (What's the privacy policy?)

[Apr 5, 2007](https://news.ycombinator.com/item?id=9124)

I think the larger issue is about getting user adoption. It is actually great case to have a situation where users overwhelm your service in a way that it outgrows a system such as this. If he ever gets that large, obviously there will be plenty of people looking to help him figure out how to make the storage portion feasible.

More interesting is the user experience. Creating something users can enjoy, agree with, and possibly part money for is a much more difficult problem to solve than figuring out to make large scale storage cost effective.

[Apr 8, 2007](https://news.ycombinator.com/item?id=10343)

I think user experience can and will be duplicated. I did post a link to an SVN front-end that has a very similar interface. Maybe the competitors are locked-in to some bad design decisions and can't quite recreate the same user experience... but that's a little optimistic.

Anyway you slice it, you need to have a profit margin. And with a commodity like storage (and the soon-to-be commodity of online storage), you have to be competitve with market prices. The reason that most YC startups can worry about user adoption is because they aren't tied down to this problem. They aren't really making commodities and the cost of makign the product isn't so suffocating.

That's why Dropbox needs to plan for moving off S3. There is so much innovation in storage backends... so much research to read. Think of Google Filesystem. It makes storage very very very cheap.

Here's a good plan for Dropbox. Use S3 as a secondary solution. The primary storage should be local to them (servers running a filesystem that takes advantage of unique properties of the workload... like Google does). When it fills up, traffic thereafter is handled by S3 instead. Then, they can relax in worrying about and scaling local storage. They can take their time buying more hardware, and rolling out software changes to the storage system. They can migrate the data from S3 to local storage at will. And now, their customers can be charged a flexible price, because they control their own expenses. In other words, think of S3 as "datacenter outsourcing".

But this might be too long-term... it might be something to worry about post-YC.

But I think it might be easy to build a storage implementation that runs local and exposes the same exact interface as S3. And, poof, we just abstract the whole backend away, and just flip a switch when we want to go one way or the other. And it reduces latency. Then you go after zero-downtime data migration from S3 to your local systems... which can be done I think... and I think you would be happy.

[Apr 5, 2007](https://news.ycombinator.com/item?id=9006)

How about making up to X GB free, and come up with a tiered charging plan for more than X?

[Apr 5, 2007](https://news.ycombinator.com/item?id=8976)

EXACTLY what I was thinking ashu!

[Apr 4, 2007](https://news.ycombinator.com/item?id=8940)

I've seen this before. It's called Coda.

[http://www.coda.cs.cmu.edu/](http://www.coda.cs.cmu.edu/)

Great work bringing this to the web, and integrating it with Windows!

[Apr 4, 2007](https://news.ycombinator.com/item?id=8908)

Was Dropbox your first idea, or did you start from another point of inspiration? How long did it take to get to a workable demo?

Great job, Drew!

[Apr 5, 2007](https://news.ycombinator.com/item?id=9247)

nope. informally came up with and tossed around 6 or 7 ideas at the same time -- not so much coding as investigating/talking to potential customers and bouncing them off other friends and entrepreneurs. this was crucial -- ideas don't really fall out of the sky, they evolve.

there were several times where i'd get really excited about one idea -- like pacing in my living room at 5:30am excited -- and then 5 days later find out (via a different set of search terms or something) there were 3 other people doing the same thing, with a head start and more money.

ultimately they say scratch your own itch -- this was a problem (syncing a 3gb file across several computers efficiently) i routinely had working on a prior company i had started and i was frustrated that no one had solved it well, and it turned out to be more promisin...